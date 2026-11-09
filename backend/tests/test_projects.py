"""Projects: every new bulk table belongs to one; Stats can filter/group by it."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import Integer, select
from sqlalchemy.dialects import postgresql

from app.api.projects import require_project
from app.db.models import BulkGenerationRun, PublishJob
from app.schemas.project import ProjectWrite
from app.services import stats


def test_project_name_is_trimmed_and_whitespace_collapsed():
    assert ProjectWrite(name="  Беттинг   Испания ").name == "Беттинг Испания"


@pytest.mark.parametrize("bad", ["", "   "])
def test_blank_project_name_is_rejected(bad):
    with pytest.raises(ValidationError):
        ProjectWrite(name=bad)


def test_a_new_table_needs_a_project():
    db = AsyncMock()
    with pytest.raises(HTTPException) as e:
        asyncio.run(require_project(db, None))
    assert e.value.status_code == 400


def test_a_deleted_project_is_rejected():
    db = AsyncMock()
    db.get.return_value = None
    with pytest.raises(HTTPException) as e:
        asyncio.run(require_project(db, 42))
    assert e.value.status_code == 400


def _sql(q) -> str:
    return str(q.compile(dialect=postgresql.dialect()))


def test_project_filter_joins_the_events_table():
    q = stats._project_scope(select(BulkGenerationRun.id), stats._GEN_T, 7)
    sql = _sql(q)
    assert "LEFT OUTER JOIN bulk_tables AS proj_table" in sql
    assert "proj_table.id = bulk_generation_runs.table_id" in sql
    assert "proj_table.project_id = " in sql


def test_publications_reach_their_table_through_source_ref():
    q = stats._project_scope(select(PublishJob.id), stats._PUB_T, 7)
    sql = _sql(q)
    assert "publish_jobs.source_ref ->> " in sql
    assert "CASE WHEN" in sql  # malformed table_id -> NULL, never a failed cast


def test_no_project_means_no_join():
    q = stats._project_scope(select(BulkGenerationRun.id), stats._GEN_T, None)
    assert "proj_table" not in _sql(q)


def test_grouping_by_project_joins_without_filtering():
    sql = _sql(stats._project_scope(select(BulkGenerationRun.id), stats._GEN_T, None, join=True))
    assert "LEFT OUTER JOIN bulk_tables AS proj_table" in sql
    assert "proj_table.project_id = " not in sql


# ---- saved Stats view ------------------------------------------------------------


def test_stats_view_accepts_a_full_view():
    from app.schemas.stats import StatsView

    v = StatsView(months=6, month="2026-10", project_id=3, only_content=True, group_by="project")
    assert v.model_dump(exclude_none=True) == {
        "months": 6, "month": "2026-10", "project_id": 3, "only_content": True, "group_by": "project",
    }


@pytest.mark.parametrize("bad", [{"group_by": "nonsense"}, {"months": 0}, {"month": "October"}])
def test_stats_view_rejects_bad_values(bad):
    from app.schemas.stats import StatsView

    with pytest.raises(ValidationError):
        StatsView(**bad)


def test_bulk_paste_schema_accepts_text():
    from app.schemas.project import ProjectBulkCreate

    assert ProjectBulkCreate(text="A\nB\n").text == "A\nB\n"
