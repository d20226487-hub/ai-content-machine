"""«Фильмы V2» — the film sites' newer CSV import (films AND serials).

Same endpoint and transport as Films (``POST {base}/import/api.php``, basic
auth, multipart ``csv_file``), so the client reuses FilmsClient and only
swaps how a row becomes a request:

  * A Films page type (not a separate kind of site): any Films domain takes
    it, with the Films login and rate limits.
  * ``record_type=film`` for every row. Films and serials are one record type;
    the site tells them apart by the CSV's own «Тип» column ("Фильм" /
    "Сериал").
  * ``mode`` from the run's operation: create → ``import_new`` (only new, an
    existing one is skipped), update → ``update_existing`` (only existing,
    a missing one is skipped), upsert → ``import_and_update``. Records are
    matched by KP ID, otherwise by title.
  * No field mapping: the table's columns ARE the CSV columns. A column whose
    name is one of ALLOWED_COLUMNS (the developer's CSV format) is sent under
    that header; any other column is left out. ``kinopoisk_id``, ``Название``
    and ``Тип`` are required (plus the site column the run publishes by).
    «Тип» matters beyond film vs serial: film and serial genres share names
    (боевик = 14 for films, 701 for serials), and without it the site may
    file a film's genres under «Сериалы» — moving the film to /serial/…
  * Like Films, an empty cell isn't sent, so an update never blanks a value
    on the site just because the table cell was empty. No ``fields[]`` — the
    developer's example request doesn't use it.
"""
from __future__ import annotations

import csv
import io
from typing import Any, Iterable

from app.cms.films import V2 as PAGE_TYPE, FilmsClient, FilmsClientError

RECORD_TYPE = "film"

# The developer's CSV header, in order. Column names are matched to these
# case-insensitively with spaces collapsed; the canonical spelling is sent.
ALLOWED_COLUMNS: tuple[str, ...] = (
    "№",
    "kinopoisk_id",
    "Название",
    "Оригинальное название",
    "Год",
    "Рейтинг КП",
    "Рейтинг IMDb",
    "Тип",
    "Жанры",
    "Подборки",
    "Страны",
    "Премьера",
    "IMDb ID",
    "Возраст",
    "Длительность, мин",
    "Описание",
    "Постер (малый)",
    "Постер",
    "Режиссер",
    "Актеры",
)
REQUIRED_COLUMNS: tuple[str, ...] = ("kinopoisk_id", "Название", "Тип")

# Other spellings people use for a column -> the canonical header.
_ALIASES = {"kinopoisk id": "kinopoisk_id", "kp id": "kinopoisk_id"}

SUPPORTED_OPERATIONS: tuple[str, ...] = ("create", "update", "upsert")
_MODE = {
    "create": "import_new",
    "update": "update_existing",
    "upsert": "import_and_update",
}


def _norm(name: str) -> str:
    # Case, extra spaces and ё/е don't matter: «Режиссёр» = «Режиссер».
    return " ".join((name or "").split()).casefold().replace("ё", "е")


_CANONICAL = {_norm(c): c for c in ALLOWED_COLUMNS}
_CANONICAL.update({_norm(k): v for k, v in _ALIASES.items()})


def is_films_v2_page_type(value: str | None) -> bool:
    return value == PAGE_TYPE


def canonical_column(name: str | None) -> str | None:
    """The CSV header a table column is sent under, or None if not allowed."""
    return _CANONICAL.get(_norm(name or ""))


def auto_field_map(
    columns: Iterable[tuple[int, str]], *, exclude_ids: Iterable[int] = ()
) -> tuple[dict[str, int], list[str], list[str]]:
    """``(field_to_column, dropped_names, missing_required)`` for a table.

    ``columns`` is ``(column_id, column_name)`` in table order. The first
    column per canonical header wins; a second one with the same header is
    dropped like any unknown column. ``exclude_ids`` (the site column) is
    never sent.
    """
    excluded = set(exclude_ids)
    mapping: dict[str, int] = {}
    dropped: list[str] = []
    for col_id, name in columns:
        if col_id in excluded:
            continue
        canon = canonical_column(name)
        if canon is None or canon in mapping:
            dropped.append(name)
            continue
        mapping[canon] = col_id
    missing = [c for c in REQUIRED_COLUMNS if c not in mapping]
    return mapping, dropped, missing


def build_request(
    operation: str, fields: dict[str, Any]
) -> tuple[dict[str, Any], str, list[str]]:
    """``(form_data, csv_text, warnings)`` for one row. Pure — unit-tested.

    ``fields`` is keyed by canonical CSV header. Raises FilmsClientError when
    the row can't produce a meaningful request.
    """
    if operation not in _MODE:
        raise FilmsClientError(
            f"Фильмы V2 supports only: {', '.join(SUPPORTED_OPERATIONS)}."
        )
    values = {
        k: str(v).strip()
        for k, v in fields.items()
        if k in _CANONICAL.values() and v is not None and str(v).strip()
    }
    missing = [c for c in REQUIRED_COLUMNS if not values.get(c)]
    if missing:
        raise FilmsClientError(
            "Required cell is empty: " + ", ".join(missing)
            + " (the site finds and creates records by KP ID / title, and «Тип» — "
            "Фильм or Сериал — decides which genres and section the record gets)."
        )
    warnings: list[str] = []
    empty = [c for c in ALLOWED_COLUMNS if c in fields and c not in values]
    if empty:
        warnings.append(
            "Empty cells, not sent (the site keeps its current value): "
            + ", ".join(empty)
        )
    columns = [(c, values[c]) for c in ALLOWED_COLUMNS if c in values]
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([h for h, _ in columns])
    writer.writerow([v for _, v in columns])
    form = {"record_type": RECORD_TYPE, "mode": _MODE[operation]}
    return form, buf.getvalue(), warnings


class FilmsV2Client(FilmsClient):
    """FilmsClient transport + response handling, V2 request shape. Used for
    Films sites when the run's page type is «Фильмы V2»."""

    cms_type = "films"

    def __init__(
        self, *, base_url: str, credentials: str | None, operation: str = "create"
    ) -> None:
        super().__init__(
            base_url=base_url, credentials=credentials,
            page_type=PAGE_TYPE, operation=operation,
        )

    def _build(self, fields: dict[str, Any]) -> tuple[dict[str, Any], str, list[str]]:
        return build_request(self.operation, fields)

    def _default_url(self) -> str | None:
        return None

    def _skip_reason(self) -> str:
        if self.operation == "create":
            return "Skipped: the film/serial already exists (Create only adds new ones)."
        return "Skipped: film/serial not found by KP ID or title."
