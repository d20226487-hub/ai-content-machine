"""Projects — the business grouping each bulk table belongs to.

Anyone signed in can list/search projects (the table-creation dropdown needs
it); only admins and SEO managers (``manager``) add, rename or delete them, in
Settings → Projects. Deleting a project doesn't delete tables: they fall back
to "no project" (FK ``ON DELETE SET NULL``).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_role
from app.db.models import BulkTable, Project, User
from app.db.session import get_db
from app.schemas.project import (
    ProjectBulkCreate,
    ProjectBulkResult,
    ProjectListResponse,
    ProjectRead,
    ProjectWrite,
)

router = APIRouter(prefix="/projects", tags=["projects"])

_MANAGE = require_role("admin", "manager")


async def _table_counts(db: AsyncSession, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = await db.execute(
        select(BulkTable.project_id, func.count(BulkTable.id))
        .where(BulkTable.project_id.in_(ids), BulkTable.deleted_at.is_(None))
        .group_by(BulkTable.project_id)
    )
    return {pid: int(n) for pid, n in rows.all()}


def _read(p: Project, count: int) -> ProjectRead:
    return ProjectRead(
        id=p.id, name=p.name, is_test=p.is_test, table_count=count,
        created_at=p.created_at,
    )


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    q: str | None = Query(default=None, description="Case-insensitive name search"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectListResponse:
    base = select(Project)
    count_stmt = select(func.count(Project.id))
    if q and q.strip():
        like = f"%{q.strip()}%"
        base = base.where(Project.name.ilike(like))
        count_stmt = count_stmt.where(Project.name.ilike(like))
    total = int((await db.execute(count_stmt)).scalar_one())
    rows = (
        await db.execute(
            base.order_by(func.lower(Project.name))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    counts = await _table_counts(db, [p.id for p in rows])
    return ProjectListResponse(
        items=[_read(p, counts.get(p.id, 0)) for p in rows],
        total=total, page=page, page_size=page_size,
    )


@router.get("/{project_id}", response_model=ProjectRead)
async def get_project(
    project_id: int,
    _actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectRead:
    p = await db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Project not found")
    counts = await _table_counts(db, [p.id])
    return _read(p, counts.get(p.id, 0))


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectWrite,
    actor: User = Depends(_MANAGE),
    db: AsyncSession = Depends(get_db),
) -> ProjectRead:
    p = Project(name=payload.name, created_by_id=actor.id)
    db.add(p)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail=f"A project named {payload.name!r} already exists.")
    await db.refresh(p)
    return _read(p, 0)


# Bigger pastes are almost certainly a mistake (wrong clipboard).
_BULK_MAX_LINES = 1000


@router.post("/bulk", response_model=ProjectBulkResult)
async def bulk_create_projects(
    payload: ProjectBulkCreate,
    actor: User = Depends(_MANAGE),
    db: AsyncSession = Depends(get_db),
) -> ProjectBulkResult:
    """Create projects from a pasted list, one name per line.

    Blank lines are ignored. A name that already exists — or repeats within
    the paste — is skipped, compared case-insensitively so "Bet" and "bet"
    can't both appear. Each skipped line is reported with its reason.
    """
    lines = payload.text.splitlines()
    if len(lines) > _BULK_MAX_LINES:
        raise HTTPException(
            status_code=400,
            detail=f"Too many lines ({len(lines)}); paste at most {_BULK_MAX_LINES} at a time.",
        )
    existing = {
        n.lower()
        for (n,) in (await db.execute(select(Project.name))).all()
    }
    result = ProjectBulkResult()
    seen: set[str] = set()
    for idx, raw in enumerate(lines, start=1):
        name = " ".join(raw.split())
        if not name:
            continue
        key = name.lower()
        if len(name) > 200:
            result.skipped.append({"line": idx, "name": name[:60] + "…", "reason": "too_long"})
            continue
        if key in existing:
            result.skipped.append({"line": idx, "name": name, "reason": "exists"})
            continue
        if key in seen:
            result.skipped.append({"line": idx, "name": name, "reason": "repeated"})
            continue
        seen.add(key)
        db.add(Project(name=name, created_by_id=actor.id))
        result.created += 1
    try:
        await db.commit()
    except IntegrityError:
        # Someone added one of these names at the same moment.
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Some of these projects were just added by someone else — paste again.",
        )
    return result


@router.patch("/{project_id}", response_model=ProjectRead)
async def rename_project(
    project_id: int,
    payload: ProjectWrite,
    _actor: User = Depends(_MANAGE),
    db: AsyncSession = Depends(get_db),
) -> ProjectRead:
    p = await db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Project not found")
    p.name = payload.name
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail=f"A project named {payload.name!r} already exists.")
    await db.refresh(p)
    counts = await _table_counts(db, [p.id])
    return _read(p, counts.get(p.id, 0))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: int,
    _actor: User = Depends(_MANAGE),
    db: AsyncSession = Depends(get_db),
) -> Response:
    p = await db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Project not found")
    # Tables keep existing; their project_id is cleared by the FK
    # (ON DELETE SET NULL), including trashed tables.
    await db.delete(p)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def require_project(db: AsyncSession, project_id: int | None) -> int:
    """Validate a project chosen for a new table (required, must exist)."""
    if project_id is None:
        raise HTTPException(status_code=400, detail="Choose a project for the table.")
    if await db.get(Project, project_id) is None:
        raise HTTPException(status_code=400, detail="That project doesn't exist (it may have been deleted).")
    return project_id
