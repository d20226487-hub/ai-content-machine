"""«Фильмы V2» is a Films page type, not a kind of site.

Commit 37eafd2 briefly had a separate ``films_v2`` domain type. V2 now runs on
ordinary Films sites (same import endpoint, same login), so turn any domain
added as ``films_v2`` back into ``films``. Data-only; nothing else changes.

Revision ID: 0076
Revises: 0075
Create Date: 2026-12-03
"""
from typing import Sequence, Union

from alembic import op


revision: str = "0076"
down_revision: Union[str, None] = "0075"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE domains SET cms_type = 'films' WHERE cms_type = 'films_v2'")


def downgrade() -> None:
    # Which sites were briefly 'films_v2' isn't recorded; leave them Films.
    pass
