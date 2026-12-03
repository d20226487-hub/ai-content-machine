"""Single-mode publish endpoint + publish job history.

Access: admin or manager (same as Domains).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete as sa_delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_role
from app.cms.custom_page_types import merged_custom_config
from app.db.models import BulkPublishRun, Domain, PublishJob, User
from app.db.session import get_db
from app.schemas.publish import (
    PublishDefaultsByCms,
    PublishDefaults,
    PublishJobDetail,
    PublishJobListResponse,
    PublishJobRead,
    PublishSingleRequest,
)
from app.schemas.domain import (
    CustomCmsDefaultsRead,
    CustomCmsDefaultsUpdate,
    FilmsDefaultsRead,
    FilmsDefaultsUpdate,
)
from app.services import custom_cms_defaults, films_defaults
from app.services.publish_rate_limit import (
    DomainRateLimits,
    CMS_TYPES,
    load_defaults,
    update_defaults,
)
from app.tasks.publish_single import publish_one_single

router = APIRouter(
    prefix="/publish",
    tags=["publish"],
    dependencies=[Depends(require_role("admin", "manager"))],
)


@router.get("/defaults", response_model=PublishDefaultsByCms)
async def get_publish_defaults(
    db: AsyncSession = Depends(get_db),
) -> PublishDefaultsByCms:
    """Publish rate limits per CMS type. WordPress REST, the in-house Custom
    CMS and a Films CSV import tolerate very different pressure, so each type
    carries its own set; a domain's own values still win over these."""
    sets = {cms: PublishDefaults(**(await load_defaults(db, cms)).__dict__) for cms in CMS_TYPES}
    return PublishDefaultsByCms(**sets)


@router.put("/defaults/{cms_type}", response_model=PublishDefaults)
async def set_publish_defaults(
    cms_type: str,
    payload: PublishDefaults,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role("admin")),
) -> PublishDefaults:
    """Admin-only: save one CMS type's defaults."""
    if cms_type not in CMS_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"cms_type must be one of: {', '.join(CMS_TYPES)}.",
        )
    saved = await update_defaults(
        db,
        cms_type,
        DomainRateLimits(**payload.model_dump()),
        updated_by_id=actor.id,
    )
    return PublishDefaults(**saved.__dict__)


# ----- shared Custom CMS connection defaults -----


@router.get("/custom-cms-defaults", response_model=CustomCmsDefaultsRead)
async def get_custom_cms_defaults(
    db: AsyncSession = Depends(get_db),
) -> CustomCmsDefaultsRead:
    """The connection config every Custom CMS domain is stamped with. Readable
    by manager too — the bulk-add screen shows what will be applied — but the
    shared password itself is never returned."""
    return await custom_cms_defaults.read_defaults(db)


@router.put("/custom-cms-defaults", response_model=CustomCmsDefaultsRead)
async def set_custom_cms_defaults(
    payload: CustomCmsDefaultsUpdate,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role("admin")),
) -> CustomCmsDefaultsRead:
    """Admin-only: edit the shared endpoint / body template / password. Existing
    domains keep their current config until re-applied (see below)."""
    return await custom_cms_defaults.update_defaults(db, payload, actor.id)


@router.post("/custom-cms-defaults/reapply")
async def reapply_custom_cms_defaults(
    db: AsyncSession = Depends(get_db),
    _actor: User = Depends(require_role("admin")),
) -> dict[str, int]:
    """Push the current config onto every live Custom CMS domain — for when the
    CMS contract changes for all sites at once (new field, moved endpoint).
    Languages, names and per-domain rate limits are left untouched."""
    updated = await custom_cms_defaults.reapply_to_domains(db)
    return {"updated": updated}


@router.get("/films-defaults", response_model=FilmsDefaultsRead)
async def get_films_defaults(
    db: AsyncSession = Depends(get_db),
) -> FilmsDefaultsRead:
    """The shared basic-auth account every Films domain uses. Readable by
    manager too (the bulk-add screen warns when it's missing); the password
    itself is never returned."""
    return await films_defaults.read_defaults(db)


@router.put("/films-defaults", response_model=FilmsDefaultsRead)
async def set_films_defaults(
    payload: FilmsDefaultsUpdate,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role("admin")),
) -> FilmsDefaultsRead:
    """Admin-only: set the shared Films login/password. New credentials are
    stamped onto every live Films domain in the same transaction — they carry
    no other per-site config, so there's nothing to preserve."""
    return await films_defaults.update_defaults(db, payload, actor.id)



@router.post("/single", response_model=PublishJobDetail, status_code=status.HTTP_202_ACCEPTED)
async def publish_single(
    payload: PublishSingleRequest,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role("admin", "manager")),
) -> PublishJobDetail:
    """Queue a single-publish job and return immediately.

    The actual HTTP call to WordPress / Custom CMS happens in a Celery worker
    (``app.tasks.publish_single.publish_one_single``). The client polls
    ``GET /publish/jobs/{id}`` to see when it lands. Why queue: the publish
    can hang up to ~330 s under retry/backoff; running it in the request
    handler made user-retries (refresh, double-submit) duplicate posts.
    """
    domain = await db.get(Domain, payload.domain_id)
    if domain is None or domain.deleted_at is not None:
        # Trashed domains are not pickable as publish targets.
        raise HTTPException(status_code=404, detail="Domain not found")
    if domain.cms_type in ("films", "films_v2"):
        # The Films import API takes table-shaped rows (film / category /
        # comment); there's no single-article shape to map a library item to.
        raise HTTPException(
            status_code=400,
            detail="Films sites are published to from a table (bulk publish).",
        )

    # Validate required fields up front (per the chosen profile when WP).
    # For Custom CMS the placeholders in body_template imply the required
    # fields; we accept whatever the caller sends.
    if domain.cms_type == "wordpress":
        cfg = domain.publish_config or {}
        # New shape: profiles[]. Legacy shape: top-level {post_type, fields}.
        profiles = cfg.get("profiles") if isinstance(cfg, dict) else None
        if isinstance(profiles, list) and profiles:
            chosen = None
            if payload.profile_name:
                chosen = next(
                    (p for p in profiles if isinstance(p, dict) and p.get("name") == payload.profile_name),
                    None,
                )
            if chosen is None:
                chosen = next((p for p in profiles if isinstance(p, dict)), None)
            field_defs = (chosen or {}).get("fields", []) if chosen else []
        else:
            field_defs = cfg.get("fields", []) if isinstance(cfg, dict) else []

        for f in field_defs:
            if not f.get("required"):
                continue
            v = payload.fields.get(f["key"])
            if v is None or v == "":
                raise HTTPException(
                    status_code=400,
                    detail=f"Missing required field: {f.get('label') or f['key']}",
                )

    # Stash the to-publish fields in a sentinel slot under payload_sent so the
    # worker can read them. payload_sent is overwritten with the actual
    # outgoing CMS body once the publish runs, so the sentinel is short-lived.
    job = PublishJob(
        domain_id=domain.id,
        source_kind="single",
        source_ref=payload.source_ref,
        status="queued",
        language=payload.language,
        profile_name=payload.profile_name,
        created_by_id=actor.id,
        payload_sent={"__fields": payload.fields},
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    # Enqueue AFTER the commit — otherwise a worker can pick the row up before
    # the row is visible.
    publish_one_single.delay(job.id)

    return _to_detail(job, domain.name, domain)


@router.get("/jobs", response_model=PublishJobListResponse)
async def list_publish_jobs(
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    status_filter: str | None = Query(None, alias="status"),
    source_kind: str | None = Query(
        None,
        description="Filter to a specific source_kind ('single' | 'bulk_row' | 'bulk_cell').",
    ),
    domain_id: int | None = None,
    generation_id: int | None = Query(
        None,
        description="Filter to jobs whose source_ref->>'generation_id' matches this id.",
    ),
    run_id: int | None = Query(
        None,
        description="Filter to jobs whose source_ref->>'run_id' matches this id (bulk runs).",
    ),
) -> PublishJobListResponse:
    base = select(PublishJob, Domain.name).join(
        Domain, Domain.id == PublishJob.domain_id, isouter=True
    )
    count_stmt = select(func.count(PublishJob.id))

    conditions = []
    if status_filter:
        conditions.append(PublishJob.status == status_filter)
    if source_kind:
        conditions.append(PublishJob.source_kind == source_kind)
    if domain_id is not None:
        conditions.append(PublishJob.domain_id == domain_id)
    if generation_id is not None:
        conditions.append(
            PublishJob.source_ref["generation_id"].astext == str(generation_id)
        )
    if run_id is not None:
        conditions.append(
            PublishJob.source_ref["run_id"].astext == str(run_id)
        )
    for c in conditions:
        base = base.where(c)
        count_stmt = count_stmt.where(c)

    total = (await db.execute(count_stmt)).scalar_one()
    base = (
        base.order_by(PublishJob.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(base)).all()
    items = [_to_read(j, dn) for (j, dn) in rows]
    return PublishJobListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get("/jobs/{job_id}", response_model=PublishJobDetail)
async def get_publish_job(
    job_id: int, db: AsyncSession = Depends(get_db)
) -> PublishJobDetail:
    job = await db.get(PublishJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Not found")
    # Fetch the full domain (not just its name) so we can reconstruct the
    # exact outgoing request as a copy-pasteable curl for debugging.
    domain = await db.get(Domain, job.domain_id) if job.domain_id else None
    # For a bulk row from a Custom-CMS run with a built-in page type ('match'),
    # the WORKER overrode the endpoint (Create → /add-sport-page, Update →
    # /update-sport-page) regardless of the domain's own endpoint_path. Mirror
    # that here so the curl preview shows the URL that was actually hit, not the
    # domain's configured endpoint.
    endpoint_override = await _match_endpoint_override(db, job, domain)
    return _to_detail(
        job, domain.name if domain else None, domain, endpoint_override=endpoint_override
    )


async def _match_endpoint_override(
    db: AsyncSession, job: PublishJob, domain: Domain | None
) -> str | None:
    """The hardcoded endpoint a built-in page type pins for this job's run, or
    None when the run uses the domain's own endpoint (ordinary / WP / single)."""
    if domain is None or domain.cms_type != "custom":
        return None
    if job.source_kind != "bulk_row" or not isinstance(job.source_ref, dict):
        return None
    run_id = job.source_ref.get("run_id")
    if run_id is None:
        return None
    try:
        run = await db.get(BulkPublishRun, int(run_id))
    except (TypeError, ValueError):
        return None
    if run is None:
        return None
    page_type = getattr(run, "custom_page_type", "ordinary")
    if page_type in (None, "ordinary"):
        return None
    cfg = merged_custom_config(domain.custom_config, page_type, operation=run.operation)
    return (cfg or {}).get("endpoint_path")


_TERMINAL_JOB_STATUSES = ("posted", "failed")


@router.delete(
    "/jobs/completed",
    status_code=status.HTTP_200_OK,
)
async def clear_completed_publish_jobs(
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role("admin", "manager")),
    source_kind: str | None = Query(
        None,
        description="Restrict the wipe to one source_kind. Omit to clear every kind.",
    ),
) -> dict:
    """Delete every publish_job in a terminal state (posted | failed).

    In-flight rows (queued / posting) are left alone — cancel them first if
    you want them gone. Pass ``source_kind=single`` from the Single Runs page
    so the wipe doesn't also clear bulk-row history (which is owned by its
    parent BulkPublishRun).
    """
    stmt = sa_delete(PublishJob).where(PublishJob.status.in_(_TERMINAL_JOB_STATUSES))
    if source_kind:
        stmt = stmt.where(PublishJob.source_kind == source_kind)
    result = await db.execute(stmt)
    await db.commit()
    return {"deleted": result.rowcount or 0}


@router.delete(
    "/jobs/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_publish_job(
    job_id: int,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_role("admin", "manager")),
) -> Response:
    job = await db.get(PublishJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Not found")
    if job.status not in _TERMINAL_JOB_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot delete a publish job in status {job.status!r}. Wait for it to finish first.",
        )
    await db.delete(job)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _extract_sent_slug(payload: object) -> str | None:
    """The slug from the outgoing body. Posted/failed jobs store the real body
    under ``slug``; a queued single job stashes the pre-normalization fields
    under the ``__fields`` sentinel. None when no slug was present."""
    if not isinstance(payload, dict):
        return None
    v = payload.get("slug")
    if isinstance(v, str):
        return v
    fields = payload.get("__fields")
    if isinstance(fields, dict) and isinstance(fields.get("slug"), str):
        return fields["slug"]
    return None


def _to_read(job: PublishJob, domain_name: str | None) -> PublishJobRead:
    return PublishJobRead(
        id=job.id,
        created_at=job.created_at,
        finished_at=job.finished_at,
        domain_id=job.domain_id,
        domain_name=domain_name,
        source_kind=job.source_kind,  # type: ignore[arg-type]
        source_ref=job.source_ref,
        status=job.status,  # type: ignore[arg-type]
        language=job.language,
        cms_post_id=job.cms_post_id,
        cms_post_url=job.cms_post_url,
        # Migration 0026: upstream HTTP code. NULL for rows that predate
        # the migration; the UI treats null as "unknown" and falls back to
        # inferring from status / error text.
        status_code=job.status_code,
        error=job.error,
        warnings=list(job.warnings) if job.warnings else None,
        profile_name=job.profile_name,
        created_by_id=job.created_by_id,
        slug=_extract_sent_slug(job.payload_sent),
    )


def _to_detail(
    job: PublishJob,
    domain_name: str | None,
    domain: Domain | None = None,
    endpoint_override: str | None = None,
) -> PublishJobDetail:
    base = _to_read(job, domain_name)
    return PublishJobDetail(
        **base.model_dump(),
        payload_sent=job.payload_sent,
        response_json=job.response_json,
        curl_preview=_build_curl_preview(job, domain, endpoint_override=endpoint_override),
    )


def _shell_single_quote(s: str) -> str:
    """Wrap a value in single quotes for a shell command, escaping any
    embedded single quotes the POSIX way (`'` → `'\\''`)."""
    return "'" + s.replace("'", "'\\''") + "'"


def _masked_auth_header(domain: Domain) -> tuple[str, str] | None:
    """The auth header that WOULD be sent, with the secret masked. We never
    read the stored credentials, so nothing sensitive can leak."""
    at = (domain.auth_type or "").strip()
    if at == "bearer":
        return ("Authorization", "Bearer <REDACTED>")
    if at == "basic_auth":
        return ("Authorization", "Basic <REDACTED>")
    if at == "api_key_header":
        # The header NAME lives in the (encrypted) credentials JSON alongside
        # the secret value; we don't decrypt it here, so show a placeholder.
        return ("<api-key-header>", "<REDACTED>")
    return None


def _build_films_curl_preview(body: dict, domain: Domain) -> str:
    """Films posts a one-row CSV as multipart, not JSON. Rebuild it as a
    two-step snippet — write ``row.csv``, then upload it — so the preview is
    runnable as-is (after swapping in the real password)."""
    import csv as _csv
    import io as _io

    from app.cms.films import ENDPOINT_PATH

    url = f"{(domain.base_url or '').rstrip('/')}{ENDPOINT_PATH}"
    row = body.get("csv_file") if isinstance(body.get("csv_file"), dict) else {}
    buf = _io.StringIO()
    writer = _csv.writer(buf, lineterminator="\n")
    writer.writerow(list(row.keys()))
    writer.writerow(list(row.values()))

    lines = [f"curl -X POST {_shell_single_quote(url)}"]
    auth = _masked_auth_header(domain)
    if auth is not None:
        lines.append(f"  -H {_shell_single_quote(f'{auth[0]}: {auth[1]}')}")
    lines.append("  -F 'csv_file=@row.csv'")
    for key in ("record_type", "mode"):
        if body.get(key):
            lines.append(f"  -F {_shell_single_quote(f'{key}={body[key]}')}")
    for field_name in body.get("fields[]") or []:
        lines.append(f"  -F {_shell_single_quote(f'fields[]={field_name}')}")
    return (
        "cat > row.csv <<'CSV'\n"
        + buf.getvalue()
        + "CSV\n\n"
        + " \\\n".join(lines)
    )


def _build_curl_preview(
    job: PublishJob, domain: Domain | None, endpoint_override: str | None = None
) -> str | None:
    """Reconstruct the exact outgoing request for this row as a copy-pasteable
    curl — method, URL, headers (auth masked) and the real JSON body that was
    sent. Returns None when there's nothing meaningful to show yet.

    ``endpoint_override`` wins over the domain's configured ``endpoint_path``
    for Custom CMS — used so built-in page types ('match') show the hardcoded
    URL the worker actually posts to (/add-sport-page | /update-sport-page),
    not the domain's own endpoint."""
    import json

    body = job.payload_sent
    # Queued single jobs stash the to-publish fields under a `__fields`
    # sentinel before the worker overwrites payload_sent with the real body —
    # nothing has hit the wire yet, so no curl.
    if not isinstance(body, dict) or "__fields" in body or domain is None:
        return None

    if domain.cms_type in ("films", "films_v2"):
        return _build_films_curl_preview(body, domain)

    base = (domain.base_url or "").rstrip("/")
    headers: list[tuple[str, str]] = [("Content-Type", "application/json")]
    auth = _masked_auth_header(domain)

    if domain.cms_type == "custom":
        endpoint_path = (
            endpoint_override
            if endpoint_override is not None
            else (domain.custom_config or {}).get("endpoint_path") or ""
        )
        url = f"{base}{endpoint_path}"
        prefix = ""
    else:
        # WordPress writes via the REST API after a lookup; we don't store the
        # resolved post type / id, so this is a best-effort approximation.
        url = f"{base}/wp-json/wp/v2/posts"
        prefix = (
            "# NOTE: approximate — WordPress first looks up the post, then "
            "POSTs to /wp-json/wp/v2/<post_type>[/<id>].\n"
        )

    if auth is not None:
        headers.append(auth)

    body_json = json.dumps(body, ensure_ascii=False)
    lines = [f"curl -X POST {_shell_single_quote(url)}"]
    for k, v in headers:
        lines.append(f"  -H {_shell_single_quote(f'{k}: {v}')}")
    lines.append(f"  -d {_shell_single_quote(body_json)}")
    return prefix + " \\\n".join(lines)
