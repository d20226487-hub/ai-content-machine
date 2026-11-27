"""Custom CMS "noindex" publish option.

A bulk publish run can set ``noindex`` on every Custom CMS page it sends:
NULL = don't send the field (the page keeps its current setting), false =
``"noindex": false`` (open for indexing), true = ``"noindex": true`` (closed).
Stored on the run and on the saved mapping (restored next time).

Revision ID: 0074
Revises: 0073
Create Date: 2026-11-27
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0074"
down_revision: Union[str, None] = "0073"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("bulk_publish_runs", "bulk_table_publish_mappings"):
        op.add_column(table, sa.Column("noindex", sa.Boolean(), nullable=True))


def downgrade() -> None:
    for table in ("bulk_publish_runs", "bulk_table_publish_mappings"):
        op.drop_column(table, "noindex")
