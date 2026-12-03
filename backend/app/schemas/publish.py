from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.cms.films import SUPPORTED_OPERATIONS as FILMS_SUPPORTED_OPERATIONS

JobStatus = Literal["queued", "posting", "posted", "failed", "skipped"]
SourceKind = Literal["single", "bulk_row"]
BulkRunStatus = Literal[
    "queued", "running", "paused", "cancelled", "done", "failed"
]
RowFilter = Literal["all", "selected", "range"]
CellFilter = Literal["all", "unpublished", "failed"]
PublishMode = Literal["single", "multi"]
# Per-run publish operation.
#   'create' — POST a new post / page.
#   'update' — For WP: resolve an existing post via lookup_kind+lookup_column_id
#              and PATCH it. For Custom CMS: send action='update' with the
#              upstream id supplied as the `id` field-to-column mapping; no
#              find_post pre-flight (the upstream resolves the id itself).
#   'upsert' — Custom CMS only. Server-side slug → existing-page lookup with
#              fallback to create when the slug isn't found. WP has no native
#              upsert and the API rejects this combination at run creation.
PublishOperation = Literal["create", "update", "upsert"]
PublishLookupKind = Literal["id", "slug"]
# How to react when a Create row's slug already exists on the target
# (in its language, per the find_post language filter). 'create' = always
# POST (WP auto-suffixes); 'skip' = log as skipped; 'update' = PATCH the
# existing post.
OnSlugConflict = Literal["create", "skip", "update"]
# Built-in Custom CMS page type. 'ordinary' uses the domain's own endpoint +
# body_template; 'match' pins the hardcoded /add-sport-page endpoint + sport
# field set (see app/cms/custom_page_types.py). WordPress runs ignore it.
CustomPageType = Literal[
    "ordinary", "match",
    # Films CMS record types (app/cms/films.py) — same column, since a run
    # targets exactly one kind of page whichever CMS it is.
    "films_news", "films_category", "films_homepage", "films_comment",
    # «Фильмы V2» (app/cms/films_v2.py): films and serials, one record type.
    "films_v2",
]


class BulkPublishRequest(BaseModel):
    table_id: int
    # 'single' (today's behavior) or 'multi' (domain + profile come from
    # cells on each row).
    mode: PublishMode = "single"

    # Single-mode targets — required when mode='single', ignored otherwise.
    domain_id: int | None = None
    profile_name: str | None = None  # WP only; '' or omitted for Custom

    # Multi-mode column refs — required when mode='multi', ignored otherwise.
    domain_column_id: int | None = None
    profile_column_id: int | None = None
    # Per-row language column (multi mode only). Cell value is lowercased
    # + trimmed and matched against the resolved domain's languages.
    # Run-level `language` becomes the fallback when this column is unset
    # OR not in multi mode.
    language_column_id: int | None = None

    language: str | None = None

    row_filter: RowFilter = "all"
    selection: dict[str, Any] | None = None  # {row_ids:[...]} or {start,end}
    cell_filter: CellFilter = "all"

    field_to_column: dict[str, int] = Field(default_factory=dict)
    back_fill: dict[str, int] = Field(default_factory=dict)

    save_mapping: bool = True

    # Create vs Update. Update mode resolves each row to an existing WP post
    # via (lookup_kind, lookup_column_id) and PATCHes it instead of posting
    # a new one. WP-only — Custom CMS in update mode is rejected at run
    # creation by the API layer (it has no PATCH/find convention).
    operation: PublishOperation = "create"
    lookup_kind: PublishLookupKind | None = None
    lookup_column_id: int | None = None

    # Slug-conflict handling on Create. Pre-checks each row's slug via the
    # WP REST API and either skips a duplicate or PATCHes it. Adds one GET
    # per row, language-aware via find_post.
    on_slug_conflict: OnSlugConflict = "create"

    # Custom CMS built-in page type. Non-default ('match') pins a hardcoded
    # endpoint + body template. WordPress runs leave this 'ordinary'.
    custom_page_type: CustomPageType = "ordinary"

    # Custom CMS only: add "alias": "<target site host>" to every request
    # body. The server ignores it for WordPress / Films rows.
    alias_domains: bool = False

    # Custom CMS only: None = don't send "noindex" (each page keeps its
    # current setting); False = "noindex": false (open for indexing);
    # True = "noindex": true (closed). Ignored for WordPress / Films rows.
    noindex: bool | None = None

    @model_validator(mode="after")
    def _validate_mode(self) -> "BulkPublishRequest":
        if self.mode == "single":
            if self.domain_id is None:
                raise ValueError("domain_id is required in single mode")
            # multi-only fields ignored even if sent
        else:
            if self.domain_column_id is None:
                raise ValueError("domain_column_id is required in multi mode")
            # profile_column_id required for WP; we can't validate per-CMS here
            # (need the resolved domain), so the API validates after looking
            # up domains. profile_column_id presence is checked there.

        # lookup_kind / lookup_column_id are WP-specific (find_post by id|slug).
        # Custom CMS update sends the upstream id via the `id` field-to-column
        # mapping instead — no find_post needed. We can't see cms_type at this
        # layer, so we don't enforce lookup_* presence here; the API layer
        # validates it for WP runs and the service-layer Custom-CMS branch
        # ignores those fields entirely.
        if self.on_slug_conflict != "create":
            # Skip / Update behaviors only apply to Create-mode runs. In
            # Update mode every row already targets an existing post; a
            # second pre-check is redundant and likely a UI mistake.
            if self.operation != "create":
                raise ValueError(
                    "on_slug_conflict applies only when operation='create'. "
                    "Update-mode runs already target an existing post."
                )
            # Without `slug` in field_to_column there's nothing to pre-check
            # (WP would derive the slug from the title server-side). Fail
            # explicitly so the user knows the toggle has no effect.
            if "slug" not in self.field_to_column:
                raise ValueError(
                    "on_slug_conflict requires 'slug' to be mapped in "
                    "field_to_column. Map a column to the slug field, or "
                    "set on_slug_conflict='create'."
                )
        # 'match' supports only Create (POST /add-sport-page) and Update
        # (POST /update-sport-page) — there's no upsert endpoint.
        if self.custom_page_type == "match" and self.operation == "upsert":
            raise ValueError(
                "The 'match' page type supports only Create and Update "
                "(there is no upsert endpoint)."
            )
        # Films: each record type allows only what its import API does —
        # categories are update-only, comments create-only.
        allowed = FILMS_SUPPORTED_OPERATIONS.get(self.custom_page_type)
        if allowed is not None and self.operation not in allowed:
            raise ValueError(
                f"Page type {self.custom_page_type!r} supports only: "
                f"{', '.join(allowed)}."
            )
        return self


class RunRename(BaseModel):
    """Body for renaming a bulk publish run. Blank clears the custom name."""

    name: str | None = Field(default=None, max_length=200)


class BulkRunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str | None = None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    table_id: int
    mode: PublishMode = "single"
    domain_id: int | None
    domain_name: str | None = None
    table_name: str | None = None
    profile_name: str | None
    language: str | None
    status: BulkRunStatus
    total: int
    done: int
    failed: int
    skipped: int
    error: str | None
    created_by_id: int | None
    operation: PublishOperation = "create"
    lookup_kind: PublishLookupKind | None = None
    lookup_column_id: int | None = None
    language_column_id: int | None = None
    on_slug_conflict: OnSlugConflict = "create"
    custom_page_type: CustomPageType = "ordinary"
    alias_domains: bool = False
    noindex: bool | None = None


class ByDomainStat(BaseModel):
    """Per-domain breakdown for a multi-mode run's detail view."""

    domain_id: int | None
    domain_name: str | None  # null when domain_id is null (unresolved)
    total: int
    posted: int
    failed: int


class BulkRunDetail(BulkRunSummary):
    row_filter: RowFilter
    selection: dict[str, Any] | None
    cell_filter: CellFilter
    field_to_column: dict[str, int]
    back_fill: dict[str, int]

    domain_column_id: int | None = None
    profile_column_id: int | None = None
    # Empty list for single-mode runs (UI hides the panel anyway).
    by_domain: list[ByDomainStat] = Field(default_factory=list)


class BulkRunListResponse(BaseModel):
    items: list[BulkRunSummary]
    total: int
    page: int
    page_size: int


class PublishedUrls(BaseModel):
    """Every published post URL for one bulk run (posted jobs with a URL), in
    row order — backs the run page's one-click "copy all URLs"."""

    urls: list[str]


class PublishMapping(BaseModel):
    field_to_column: dict[str, int] = Field(default_factory=dict)
    back_fill: dict[str, int] = Field(default_factory=dict)
    language: str | None = None
    # Multi-mode only: which columns held domain / profile last time. Null
    # for single-mode mappings; the UI ignores them in that case.
    domain_column_id: int | None = None
    profile_column_id: int | None = None
    language_column_id: int | None = None
    # Remembered Create/Update choice + lookup target, so the modal restores
    # the same shape next time the user opens it for this (table, mode).
    operation: PublishOperation = "create"
    lookup_kind: PublishLookupKind | None = None
    lookup_column_id: int | None = None
    on_slug_conflict: OnSlugConflict = "create"
    custom_page_type: CustomPageType = "ordinary"
    alias_domains: bool = False
    noindex: bool | None = None


class PublishDefaults(BaseModel):
    """Global publish rate-limit defaults. Mirrored on each domain as a nullable
    override; NULL on the domain means "use the value from here".
    """

    requests_per_minute: int = Field(..., ge=1, le=100000)
    max_concurrency: int = Field(..., ge=1, le=1000)
    inter_request_delay_ms: int = Field(..., ge=0, le=600000)
    retry_max_attempts: int = Field(..., ge=0, le=20)
    backoff_base_ms: int = Field(..., ge=0, le=600000)
    backoff_jitter_ms: int = Field(..., ge=0, le=600000)
    respect_retry_after: bool


class PublishDefaultsByCms(BaseModel):
    """Publish defaults per CMS type. Each set is what a domain of that type
    uses unless the domain itself overrides the value."""

    wordpress: PublishDefaults
    custom: PublishDefaults
    films: PublishDefaults


class PublishSingleRequest(BaseModel):
    domain_id: int
    fields: dict[str, Any] = Field(default_factory=dict)
    language: str | None = None
    profile_name: str | None = None  # WP only; Custom ignores
    source_ref: dict[str, Any] | None = None  # e.g. {"generation_id": 5, "prompt_id": 3}


class PublishJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    finished_at: datetime | None
    domain_id: int | None
    domain_name: str | None = None
    source_kind: SourceKind
    source_ref: dict[str, Any] | None
    status: JobStatus
    language: str | None
    cms_post_id: str | None
    cms_post_url: str | None
    # Upstream HTTP status code (100–599). None for rows that landed
    # before migration 0026, or for rows where the request never reached
    # an HTTP layer (e.g. SSRF guard rejecting the URL pre-flight).
    status_code: int | None = None
    error: str | None
    warnings: list[str] | None = None
    profile_name: str | None = None
    created_by_id: int | None
    # The slug actually sent to the CMS (post-normalization), pulled from the
    # outgoing body so it's visible per-row in the publish tables. None when no
    # slug field was sent (e.g. an empty slug that got dropped from the body).
    slug: str | None = None


class PublishJobDetail(PublishJobRead):
    payload_sent: dict[str, Any] | None
    response_json: dict[str, Any] | None
    # A copy-pasteable `curl` reproducing the exact request sent for this row
    # (method + URL + headers + the actual JSON body). Auth headers are masked.
    # None when nothing was sent yet (queued) or the target can't be resolved.
    curl_preview: str | None = None


class PublishJobListResponse(BaseModel):
    items: list[PublishJobRead]
    total: int
    page: int
    page_size: int
