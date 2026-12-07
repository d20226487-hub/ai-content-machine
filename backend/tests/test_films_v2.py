"""«Фильмы V2»: column auto-mapping, request shape and response handling."""
from __future__ import annotations

import csv
import io

import httpx
import pytest

import app.cms.films as films_mod
from app.cms.films import FilmsClientError
from app.cms.films_v2 import (
    ALLOWED_COLUMNS,
    FilmsV2Client,
    auto_field_map,
    build_request,
    canonical_column,
)

# The developer's sample CSV header (kp-check-…-test-film.csv), plus «Подборки»
# (split out of «Жанры» by the developer later).
SAMPLE_HEADER = [
    "№", "kinopoisk_id", "Название", "Оригинальное название", "Год", "Рейтинг КП",
    "Рейтинг IMDb", "Тип", "Жанры", "Подборки", "Страны", "Премьера", "IMDb ID", "Возраст",
    "Длительность, мин", "Описание", "Постер (малый)", "Постер", "Режиссер", "Актеры",
]


def test_allowed_columns_match_sample_csv():
    assert list(ALLOWED_COLUMNS) == SAMPLE_HEADER


@pytest.mark.parametrize(
    "name,expected",
    [
        ("Название", "Название"),
        ("  название ", "Название"),
        ("KINOPOISK_ID", "kinopoisk_id"),
        ("Kinopoisk ID", "kinopoisk_id"),
        ("Длительность,  мин", "Длительность, мин"),
        ("Режиссёр", "Режиссер"),
        ("АКТЁРЫ", "Актеры"),
        ("Сайт", None),
        ("SEO text", None),
    ],
)
def test_canonical_column(name, expected):
    assert canonical_column(name) == expected


def test_auto_field_map_drops_unknown_and_site_column():
    cols = [(1, "Сайт"), (2, "kinopoisk_id"), (3, "Название"), (4, "Тип"),
            (5, "SEO text"), (6, "название")]
    mapping, dropped, missing = auto_field_map(cols, exclude_ids=[1])
    assert mapping == {"kinopoisk_id": 2, "Название": 3, "Тип": 4}
    assert dropped == ["SEO text", "название"]  # unknown + duplicate header
    assert missing == []


def test_auto_field_map_reports_missing_required():
    _, _, missing = auto_field_map([(1, "Сайт"), (2, "Название")], exclude_ids=[1])
    assert missing == ["kinopoisk_id", "Тип"]


def test_tip_column_is_required():
    """Without «Тип» the site may file a film's genres under «Сериалы»."""
    _, _, missing = auto_field_map([(1, "kinopoisk_id"), (2, "Название")])
    assert missing == ["Тип"]
    with pytest.raises(FilmsClientError, match="Тип"):
        build_request("update", {"kinopoisk_id": "5437088", "Название": "Мандалорец и Грогу",
                                 "Жанры": "фантастика, фэнтези", "Тип": "  "})


@pytest.mark.parametrize(
    "op,mode", [("create", "import_new"), ("update", "update_existing"),
                ("upsert", "import_and_update")],
)
def test_build_request_modes_and_csv(op, mode):
    form, text, warnings = build_request(
        op,
        {"Название": "Айда!", "kinopoisk_id": "7283766", "Тип": "Сериал",
         "Описание": "", "Год": "2026"},
    )
    assert form == {"record_type": "film", "mode": mode}
    header, row = list(csv.reader(io.StringIO(text)))
    # Canonical order, empty cells left out.
    assert header == ["kinopoisk_id", "Название", "Год", "Тип"]
    assert row == ["7283766", "Айда!", "2026", "Сериал"]
    assert warnings and "Описание" in warnings[0]


def test_build_request_requires_kp_id_and_title():
    with pytest.raises(FilmsClientError, match="kinopoisk_id"):
        build_request("upsert", {"Название": "X", "kinopoisk_id": " "})


def _client(monkeypatch, response_json, status=200):
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(status, json=response_json)

    monkeypatch.setattr(films_mod, "validate_public_url", lambda url: None)
    monkeypatch.setattr(films_mod, "SafeAsyncTransport", lambda: httpx.MockTransport(handler))
    c = FilmsV2Client(base_url="https://lordfilmru.click", credentials="u:p", operation="upsert")
    return c, sent


@pytest.mark.asyncio
async def test_publish_records_url_and_id(monkeypatch):
    c, sent = _client(monkeypatch, {
        "ok": True,
        "data": {"created": 1, "updated": 0, "skipped": 0,
                 "urls": [{"id": 42, "action": "created", "title": "Айда!",
                           "url": "/serialy/42-ayda.html"}]},
    })
    r = await c.publish_post(fields={"kinopoisk_id": "7283766", "Название": "Айда!", "Тип": "Сериал"})
    assert r.ok
    assert r.cms_post_id == "42"
    assert r.cms_post_url == "https://lordfilmru.click/serialy/42-ayda.html"
    body = sent[0].content
    assert b'name="record_type"\r\n\r\nfilm' in body
    assert b'name="mode"\r\n\r\nimport_and_update' in body
    assert b"fields[]" not in body
    assert r.payload_sent["csv_file"] == {"kinopoisk_id": "7283766", "Название": "Айда!", "Тип": "Сериал"}


@pytest.mark.asyncio
async def test_publish_ok_without_url_has_no_default_link(monkeypatch):
    c, _ = _client(monkeypatch, {"ok": True, "data": {"created": 0, "updated": 1, "skipped": 0}})
    r = await c.publish_post(fields={"kinopoisk_id": "1", "Название": "X", "Тип": "Фильм"})
    assert r.ok and r.cms_post_url is None


@pytest.mark.asyncio
async def test_publish_skip_reason(monkeypatch):
    c, _ = _client(monkeypatch, {"ok": True, "data": {"created": 0, "updated": 0, "skipped": 1}})
    c.operation = "update"
    r = await c.publish_post(fields={"kinopoisk_id": "1", "Название": "X", "Тип": "Фильм"})
    assert not r.ok and "not found by KP ID or title" in r.error


def test_v2_is_a_films_page_type():
    """V2 runs on ordinary Films sites: same page-type family, all operations."""
    from app.cms.films import PAGE_TYPES, SUPPORTED_OPERATIONS, is_films_page_type

    assert is_films_page_type("films_v2") and "films_v2" in PAGE_TYPES
    assert SUPPORTED_OPERATIONS["films_v2"] == ("create", "update", "upsert")


def test_registry_routes_v2_runs_on_films_sites():
    from types import SimpleNamespace

    from app.cms.films import FilmsClient
    from app.cms.registry import get_cms_client

    domain = SimpleNamespace(
        cms_type="films", base_url="https://lordfilmru.click",
        credentials_encrypted=None, auth_type="basic_auth",
    )
    v2 = get_cms_client(domain, page_type="films_v2", operation="update")
    assert isinstance(v2, FilmsV2Client) and v2.operation == "update"
    news = get_cms_client(domain, page_type="films_news", operation="update")
    assert type(news) is FilmsClient


def test_podborki_sent_separately_from_genres():
    form, csv_text, _ = build_request("update", {
        "kinopoisk_id": "5437088", "Название": "Мандалорец и Грогу", "Тип": "Фильм",
        "Жанры": "фантастика, боевик", "Подборки": "12, Фильмы про космос",
    })
    header, row = csv_text.strip().split("\n")
    assert header == "kinopoisk_id,Название,Тип,Жанры,Подборки"
    assert row.endswith('"фантастика, боевик","12, Фильмы про космос"')
    assert canonical_column("  подборки ") == "Подборки"
