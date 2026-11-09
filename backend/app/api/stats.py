"""Statistics — monthly bulk-generation + publication + spend rollup.

Read access: admin or manager. Everything is aggregated on the fly from the
durable per-item logs (see services/stats.py); no new data is stored.
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_role
from app.db.models import AppSetting, User
from app.db.session import get_db
from app.schemas.stats import StatsResponse, StatsView
from app.services import stats as stats_svc

router = APIRouter(
    prefix="/stats",
    tags=["stats"],
    dependencies=[Depends(get_current_user)],
)


@router.get("", response_model=StatsResponse)
async def get_stats(
    month: str | None = Query(default=None, description="Specific 'YYYY-MM'; overrides `months`"),
    months: int = Query(default=12, ge=1, le=36, description="Lookback window (calendar months)"),
    user_id: int | None = Query(default=None),
    domain_id: int | None = Query(default=None),
    project_id: int | None = Query(default=None, description="Only events on tables of this project"),
    group_by: str = Query(default="user", description="user | table | project | domain | channel"),
    only_content: bool = Query(
        default=False,
        description="Count only publications that shipped a non-empty content field",
    ),
    _viewer: User = Depends(require_role("admin", "manager")),
    db: AsyncSession = Depends(get_db),
) -> StatsResponse:
    """Monthly figures + a one-dimension breakdown, honoring month/user/domain filters."""
    return await stats_svc.get_stats(
        db,
        month=month,
        months=months,
        user_id=user_id,
        domain_id=domain_id,
        project_id=project_id,
        group_by=group_by,
        only_content=only_content,
    )


# ---------- saved view (per user) ----------
#
# The page's filters + grouping, remembered per account (not per browser) so
# the view follows the user across devices. Stored in app_settings under a
# per-user key — a handful of small JSON values, no table of its own.


def _view_key(user_id: int) -> str:
    return f"stats_view:{user_id}"


@router.get("/view", response_model=StatsView)
async def get_saved_view(
    db: AsyncSession = Depends(get_db),
    viewer: User = Depends(require_role("admin", "manager")),
) -> StatsView:
    row = await db.get(AppSetting, _view_key(viewer.id))
    if row is None or not isinstance(row.value, dict):
        return StatsView()
    try:
        return StatsView.model_validate(row.value)
    except ValueError:
        # A stored view from an older shape: ignore it rather than break the page.
        return StatsView()


@router.put("/view", response_model=StatsView)
async def save_view(
    payload: StatsView,
    db: AsyncSession = Depends(get_db),
    viewer: User = Depends(require_role("admin", "manager")),
) -> StatsView:
    value = payload.model_dump(exclude_none=True)
    await db.execute(
        pg_insert(AppSetting)
        .values(key=_view_key(viewer.id), value=value, updated_by_id=viewer.id)
        .on_conflict_do_update(
            index_elements=["key"], set_={"value": value, "updated_by_id": viewer.id}
        )
    )
    await db.commit()
    return payload
