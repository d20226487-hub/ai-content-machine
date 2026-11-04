"""Content generators share tables among themselves.

A content generator sees and edits their own tables AND tables created by any
other content generator — but never managers' or admins' tables. Delete/trash
stays owner-only (admins excepted), same as for managers.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql

from app.api.library import _can_access, _visible_tables_clause


def _user(uid: int, role: str):
    return SimpleNamespace(id=uid, role=SimpleNamespace(name=role))


def _table(owner: int | None):
    return SimpleNamespace(created_by_id=owner)


CG_A, CG_B, MGR, ADM = _user(5, "content_generator"), _user(6, "content_generator"), _user(4, "manager"), _user(1, "admin")


@pytest.mark.parametrize("level", ["read", "write"])
def test_content_generator_can_open_and_edit_another_generators_table(level):
    assert _can_access(CG_A, _table(CG_B.id), level, creator_role="content_generator")


@pytest.mark.parametrize("creator_role", ["manager", "admin", None])
@pytest.mark.parametrize("level", ["read", "write"])
def test_content_generator_cannot_see_manager_or_admin_tables(level, creator_role):
    assert not _can_access(CG_A, _table(99), level, creator_role=creator_role)


def test_content_generator_cannot_delete_a_shared_table():
    assert not _can_access(CG_A, _table(CG_B.id), "delete", creator_role="content_generator")


def test_owner_keeps_full_access():
    for level in ("read", "write", "delete"):
        assert _can_access(CG_A, _table(CG_A.id), level)


def test_manager_and_admin_unchanged():
    assert _can_access(MGR, _table(CG_A.id), "write")
    assert not _can_access(MGR, _table(CG_A.id), "delete")
    assert _can_access(ADM, _table(CG_A.id), "delete")


def _sql(clause) -> str:
    return str(clause.compile(dialect=postgresql.dialect()))


def test_list_filter_for_content_generators_includes_other_generators():
    sql = _sql(_visible_tables_clause(CG_A))
    # own tables OR tables whose creator has the content_generator role
    assert "bulk_tables.created_by_id = " in sql
    assert "roles.name = " in sql and " IN " in sql


def test_list_filter_is_open_for_managers_and_admins():
    assert _visible_tables_clause(MGR) is None
    assert _visible_tables_clause(ADM) is None


def test_other_roles_still_see_only_their_own():
    sql = _sql(_visible_tables_clause(_user(9, "viewer")))
    assert "roles" not in sql
