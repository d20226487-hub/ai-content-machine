"""Custom CMS "alias domains" publish option.

When a bulk publish run has ``alias_domains`` on, every Custom CMS request
body also carries ``"alias": "<target site host>"``. Stored on the run (so the
worker and the run page see it) and on the saved mapping (so the modal
restores it next time).

Revision ID: 0073
Revises: 0072
Create Date: 2026-11-16
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0073"
down_revision: Union[str, None] = "0072"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("bulk_publish_runs", "bulk_table_publish_mappings"):
        op.add_column(
            table,
            sa.Column(
                "alias_domains",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        )


def downgrade() -> None:
    for table in ("bulk_publish_runs", "bulk_table_publish_mappings"):
        op.drop_column(table, "alias_domains")
