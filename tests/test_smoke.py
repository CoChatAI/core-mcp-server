"""Live-API smoke tests for the CORE MCP server.

Requires CORE_API_KEY in the environment. Run with `pytest tests/ -v`.
Skip in CI without a key via `pytest -m "not live"`.
"""

from __future__ import annotations

import os

import pytest

if not (os.environ.get("CORE_API_KEY") or os.environ.get("CORE_DEFAULT_API_KEY")):
    pytest.skip("CORE_API_KEY not set", allow_module_level=True)

import server  # noqa: E402  (imported after env-var skip)


pytestmark = [pytest.mark.live, pytest.mark.asyncio]


async def test_search_works_returns_hits():
    res = await server.search_works("machine learning", limit=3)
    assert res["totalHits"] > 0
    assert len(res["results"]) <= 3


async def test_search_works_with_scroll():
    first = await server.search_works("climate change", limit=2, scroll="*")
    assert "scrollId" in first
    second = await server.search_works(
        "climate change", limit=2, scroll=first["scrollId"]
    )
    first_ids = {r.get("id") for r in first["results"]}
    second_ids = {r.get("id") for r in second["results"]}
    assert not (first_ids & second_ids)


async def test_get_work_known_id():
    # Pull a known ID from a fresh search to avoid hard-coding stale IDs.
    res = await server.search_works("neural network", limit=1)
    core_id = res["results"][0]["id"]
    work = await server.get_work(core_id)
    assert str(work.get("id")) == str(core_id)


async def test_discover_known_doi():
    # A widely-indexed DOI: the AlexNet paper.
    res = await server.discover("10.1145/3065386")
    assert isinstance(res, dict)


async def test_search_data_providers():
    res = await server.search_data_providers("arxiv", limit=3)
    assert "totalHits" in res


async def test_search_journals():
    res = await server.search_journals("nature", limit=3)
    assert "totalHits" in res
