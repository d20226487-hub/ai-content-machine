"""Custom CMS "noindex" publish option.

None (default) → the field isn't sent, so each page keeps its setting.
False → "noindex": false (open for indexing); True → "noindex": true.
A real JSON boolean either way — `false` must not be dropped as "empty".
"""
from __future__ import annotations

import json

import httpx
import pytest

import app.cms.custom as custom_mod
from app.cms.custom import CustomCmsClient
from app.schemas.publish import BulkPublishRequest, PublishMapping


def _capture(monkeypatch) -> list[bytes]:
    sent: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request.content)
        return httpx.Response(200, json={"id": 1})

    monkeypatch.setattr(custom_mod, "validate_public_url", lambda url: None)
    monkeypatch.setattr(custom_mod, "SafeAsyncTransport", lambda: httpx.MockTransport(handler))
    return sent


def _client() -> CustomCmsClient:
    return CustomCmsClient(
        base_url="https://zazino-cash.org",
        credentials="LOGIN:PASSWORD",
        auth_type="basic_auth",
        custom_config={
            "endpoint_path": "/index.php?__add_content=1",
            "body_template": {
                "lang": "{{lang}}",
                "slug": "{{slug}}",
                "action": "{{action}}",
                "title": "{{title}}",
                "content": "{{content}}",
            },
        },
    )


FIELDS = {
    "slug": "casino/crash-games",
    "action": "upsert",
    "title": "casino/crash-games",
    "content": "<h1>Краш-игры</h1>",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [False, True])
async def test_noindex_sent_as_json_boolean(monkeypatch, value):
    sent = _capture(monkeypatch)
    c = _client()
    c.extra_body["noindex"] = value
    r = await c.publish_post(fields=dict(FIELDS), language="ru-AZ")
    assert r.ok
    body = json.loads(sent[0])
    assert body["noindex"] is value
    assert body["lang"] == "ru-AZ" and body["action"] == "upsert"
    # Literally `false`/`true` on the wire, not a string.
    wire = sent[0].replace(b" ", b"")
    assert (b'"noindex":true' if value else b'"noindex":false') in wire


@pytest.mark.asyncio
async def test_noindex_absent_by_default(monkeypatch):
    sent = _capture(monkeypatch)
    r = await _client().publish_post(fields=dict(FIELDS), language="ru-AZ")
    assert r.ok
    assert "noindex" not in json.loads(sent[0])


def test_schema_tri_state():
    base = dict(table_id=1, mode="single", domain_id=2, row_filter="all", field_to_column={"title": 10})
    assert BulkPublishRequest(**base).noindex is None
    assert BulkPublishRequest(**base, noindex=False).noindex is False
    assert BulkPublishRequest(**base, noindex=True).noindex is True
    assert PublishMapping().noindex is None
