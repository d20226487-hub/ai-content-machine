"""Projects: a project per bulk table, for per-project stats.

* ``projects`` — id, unique name, ``is_test`` flag, created_by.
* ``bulk_tables.project_id`` — nullable FK, SET NULL when a project is deleted
  (existing tables start without a project; new ones must pick one).
* ``gdocs_import_runs.target_project_id`` — the Google Docs importer builds its
  table in a Celery task, so the chosen project rides on the run, like
  ``target_folder_id``.
* Seeds one test project ("Тестовый проект", ``is_test``) for test tables.

Revision ID: 0072
Revises: 0071
Create Date: 2026-11-09
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0072"
down_revision: Union[str, None] = "0071"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("is_test", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.UniqueConstraint("name", name="uq_projects_name"),
    )
    op.add_column(
        "bulk_tables",
        sa.Column(
            "project_id",
            sa.Integer(),
            sa.ForeignKey("projects.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_bulk_tables_project_id", "bulk_tables", ["project_id"])
    op.add_column(
        "gdocs_import_runs",
        sa.Column("target_project_id", sa.Integer(), nullable=True),
    )
    op.execute(
        "INSERT INTO projects (name, is_test) VALUES ('Тестовый проект', true)"
    )


def downgrade() -> None:
    op.drop_column("gdocs_import_runs", "target_project_id")
    op.drop_index("ix_bulk_tables_project_id", table_name="bulk_tables")
    op.drop_column("bulk_tables", "project_id")
    op.drop_table("projects")
