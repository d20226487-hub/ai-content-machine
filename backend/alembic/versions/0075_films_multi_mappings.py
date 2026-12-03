"""Films publishes in multi-site mode only: carry remembered mappings over.

The bulk publish dialog no longer offers single-site mode for Films (every
Films run targets the sites named in the table). Saved single-site Films
mappings would then never be read again, so a table that remembered e.g. the
«Главная» page type would reopen on the default. For every table that has a
single-site Films mapping but no multi-site mapping yet, copy its most
recently updated one into a multi-site mapping. The domain column is left
empty — the dialog detects the table's site column on open.

Data-only and idempotent (tables that already have a multi mapping are
skipped); the single-site rows are kept, so downgrade is a no-op.

Revision ID: 0075
Revises: 0074
Create Date: 2026-12-03
"""
from typing import Sequence, Union

from alembic import op


revision: str = "0075"
down_revision: Union[str, None] = "0074"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO bulk_table_publish_mappings (
            table_id, mode, domain_id, profile_name, domain_column_id,
            profile_column_id, language_column_id, field_to_column, back_fill,
            language, operation, lookup_kind, lookup_column_id,
            on_slug_conflict, custom_page_type, alias_domains, noindex,
            updated_by_id
        )
        SELECT DISTINCT ON (s.table_id)
            s.table_id, 'multi', NULL, '', NULL,
            NULL, s.language_column_id, s.field_to_column, s.back_fill,
            NULL, s.operation, s.lookup_kind, s.lookup_column_id,
            s.on_slug_conflict, s.custom_page_type, s.alias_domains, s.noindex,
            s.updated_by_id
        FROM bulk_table_publish_mappings s
        WHERE s.mode = 'single'
          AND s.custom_page_type LIKE 'films%'
          AND NOT EXISTS (
              SELECT 1 FROM bulk_table_publish_mappings m
              WHERE m.table_id = s.table_id AND m.mode = 'multi'
          )
        ORDER BY s.table_id, s.updated_at DESC
        """
    )


def downgrade() -> None:
    # Data carry-over only; the original single-site rows were never touched.
    pass
