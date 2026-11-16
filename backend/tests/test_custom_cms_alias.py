"""Custom CMS "alias domains" publish option.

With the option on, every request body also carries
``"alias": "<target site host>"`` — even when the domain's body_template has
no placeholder for it. Off (the default), the body is unchanged.
"""
from __future__ import annotations

import json

import httpx
import pytest

import app.cms.custom as custom_mod
from app.cms.custom import CustomCmsClient
from app.schemas.publish import BulkPublishRequest, PublishMapping
from app.services.bulk_publish import alias_host


@pytest.mark.parametrize(
    "base_url,expected",
    [
        ("https://zazino-cash.net", "zazino-cash.net"),
        ("https://Site.COM:8443/path/", "site.com"),
        ("http://sub.example.org", "sub.example.org"),
        ("example.net", "example.net"),
        ("", None),
        (None, None),
    ],
)
def test_alias_host(base_url, expected):
    assert alias_host(base_url) == expected


def _capture(monkeypatch) -> list[dict]:
    """Route the client's HTTP call into a list instead of the network."""
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"id": 7, "url": "/en/x/"})

    monkeypatch.setattr(custom_mod, "validate_public_url", lambda url: None)
    monkeypatch.setattr(custom_mod, "SafeAsyncTransport", lambda: httpx.MockTransport(handler))
    return sent


def _client() -> CustomCmsClient:
    return CustomCmsClient(
        base_url="https://zazino-cash.net",
        credentials="tok",
        auth_type="bearer",
        custom_config={
            "endpoint_path": "/api/pages",
            "body_template": {"title": "{{title}}", "action": "{{action}}"},
            "response_id_path": "id",
        },
    )


@pytest.mark.asyncio
async def test_alias_added_to_body(monkeypatch):
    sent = _capture(monkeypatch)
    c = _client()
    c.extra_body["alias"] = "zazino-cash.net"
    r = await c.publish_post(fields={"title": "Hello", "action": "create"})
    assert r.ok
    assert sent == [{"title": "Hello", "action": "create", "alias": "zazino-cash.net"}]
    # What the run page / curl preview shows is the real body, alias included.
    assert r.payload_sent["alias"] == "zazino-cash.net"


@pytest.mark.asyncio
async def test_no_alias_by_default(monkeypatch):
    sent = _capture(monkeypatch)
    r = await _client().publish_post(fields={"title": "Hello", "action": "create"})
    assert r.ok
    assert sent == [{"title": "Hello", "action": "create"}]


def test_schemas_default_off():
    req = BulkPublishRequest(
        table_id=1, mode="single", domain_id=2, row_filter="all",
        field_to_column={"title": 10},
    )
    assert req.alias_domains is False
    assert PublishMapping().alias_domains is False
    assert BulkPublishRequest(
        table_id=1, mode="single", domain_id=2, row_filter="all",
        field_to_column={"title": 10}, alias_domains=True,
    ).alias_domains is True
