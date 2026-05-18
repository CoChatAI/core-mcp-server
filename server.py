"""CORE MCP server.

Exposes the CORE v3 API (https://api.core.ac.uk/v3/) as MCP tools — search
across 431M+ scholarly works and 46M+ open-access full texts, lookup by DOI,
fetch journal/data-provider metadata, and resolve PDF download URLs.

CORE requires an API key. Sign up at https://core.ac.uk/services/api.

Auth strategy (hybrid) — env var names follow the CoChat MCP_API_<TEMPLATE>_<FIELD>
convention (mirrors MCP_OAUTH_<TEMPLATE>_<FIELD> for OAuth-based MCPs):
  - MCP_API_CORE_KEY — per-session key injected by the stdio-to-stream proxy
    from the user's bearer token, when set.
  - MCP_API_CORE_DEFAULT_KEY — container-level fallback used when no per-session
    key is provided. Set this on the proxy sidecar via env / Secrets Manager.

For backward compatibility, legacy CORE_API_KEY / CORE_DEFAULT_API_KEY are also
honored if the new names are unset.

If no key is found at all, the server fails fast at startup with a clear error.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("core-mcp")

API_BASE = "https://api.core.ac.uk/v3"
USER_AGENT = os.environ.get("USER_AGENT", "CoChat CORE MCP (hello@cochat.ai)")
HTTP_TIMEOUT = float(os.environ.get("HTTP_TIMEOUT", "30"))


def _resolve_api_key() -> str:
    """Pick per-session key if set, else fall back to container-level default.

    Checked in order:
      1. MCP_API_CORE_KEY         (per-session, preferred name)
      2. CORE_API_KEY             (per-session, legacy alias)
      3. MCP_API_CORE_DEFAULT_KEY (container-level fallback, preferred name)
      4. CORE_DEFAULT_API_KEY     (container-level fallback, legacy alias)
    """
    for name in (
        "MCP_API_CORE_KEY",
        "CORE_API_KEY",
        "MCP_API_CORE_DEFAULT_KEY",
        "CORE_DEFAULT_API_KEY",
    ):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    raise RuntimeError(
        "No CORE API key found. Set MCP_API_CORE_KEY (per-session) or "
        "MCP_API_CORE_DEFAULT_KEY (container-level). Sign up at "
        "https://core.ac.uk/services/api."
    )


API_KEY = _resolve_api_key()


mcp = FastMCP(
    "CORE",
    instructions=(
        "Search CORE, the world's largest aggregator of open-access research "
        "(431M+ works, 46M+ full texts across every discipline). Best for "
        "cross-disciplinary discovery, finding open versions of paywalled "
        "papers, and journal/repository lookup."
    ),
    dependencies=["httpx"],
)


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=HTTP_TIMEOUT,
        headers={
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {API_KEY}",
            "Accept": "application/json",
        },
        follow_redirects=True,
    )


async def _post_json(path: str, body: dict[str, Any]) -> dict:
    async with _client() as c:
        r = await c.post(f"{API_BASE}{path}", json=body)
        r.raise_for_status()
        return r.json()


async def _get_json(path: str, params: dict[str, Any] | None = None) -> dict:
    async with _client() as c:
        r = await c.get(f"{API_BASE}{path}", params=params)
        r.raise_for_status()
        return r.json()


@mcp.tool()
async def search_works(
    query: str,
    limit: int = 25,
    offset: int = 0,
    scroll: str | None = None,
    sort: str | None = None,
) -> dict:
    """Search CORE for scholarly works.

    Args:
        query: CORE query string. Supports field qualifiers like
            title:"machine learning", authors:Hinton, yearPublished:[2020 TO 2024],
            documentType:"research", language.code:en. Plain terms search the
            full text index.
        limit: Results per page (1-100, default 25).
        offset: Pagination offset for shallow pagination (default 0).
            Capped at 10,000 by CORE; use `scroll` for deeper pagination.
        scroll: Scroll cursor for deep pagination. First call: pass scroll="*".
            Subsequent calls: pass the value of `scrollId` from the previous
            response. Mutually exclusive with offset.
        sort: Optional sort, e.g. "relevance" (default), "publishedDate:desc",
            "citationCount:desc".

    Returns: dict with totalHits, results[], and (when scrolling) scrollId.
    """
    body: dict[str, Any] = {
        "q": query,
        "limit": max(1, min(int(limit), 100)),
    }
    if scroll is not None:
        body["scroll"] = True
        if scroll != "*":
            body["scroll_id"] = scroll
    else:
        body["offset"] = max(0, int(offset))
    if sort:
        body["sort"] = sort
    return await _post_json("/search/works", body)


@mcp.tool()
async def get_work(core_id: int | str) -> dict:
    """Fetch full metadata for one CORE work.

    Args:
        core_id: CORE numeric work ID, e.g. 12345678.

    Returns: Work record with title, authors, abstract, DOI, yearPublished,
        downloadUrl, fullText (when available), links to source repository,
        and citation count.
    """
    return await _get_json(f"/works/{core_id}")


@mcp.tool()
async def download_work(core_id: int | str) -> dict:
    """Resolve the open-access PDF download URL for a CORE work.

    Args:
        core_id: CORE numeric work ID.

    Returns: dict with `download_url` (the resolved URL — follow it to fetch
        the PDF) and `core_id`. Returns null url if no open-access full text
        is hosted. We deliberately do NOT proxy the PDF bytes through MCP —
        the LLM should receive the URL and let downstream tooling fetch it.
    """
    async with _client() as c:
        r = await c.get(
            f"{API_BASE}/works/{core_id}/download",
            follow_redirects=False,
        )
        if r.status_code in (301, 302, 303, 307, 308):
            return {"core_id": str(core_id), "download_url": r.headers.get("location")}
        if r.status_code == 200:
            return {
                "core_id": str(core_id),
                "download_url": str(r.url),
            }
        if r.status_code == 404:
            return {"core_id": str(core_id), "download_url": None}
        r.raise_for_status()
        return {"core_id": str(core_id), "download_url": None}


@mcp.tool()
async def discover(doi: str) -> dict:
    """Look up a CORE work by DOI.

    Args:
        doi: DOI string, e.g. "10.1038/nature12373". Plain DOI (no URL prefix).

    Returns: Matched work record, or empty results if the DOI is not indexed.
    """
    return await _get_json("/discover", {"doi": doi})


@mcp.tool()
async def search_data_providers(query: str, limit: int = 25, offset: int = 0) -> dict:
    """Search CORE's registry of data providers (repositories, journals).

    Args:
        query: Free-text search over data provider names/metadata.
        limit: Results per page (1-100, default 25).
        offset: Pagination offset (default 0).

    Returns: dict with totalHits and results[] — each entry has provider id,
        name, type, location, homepage URL, and stats.
    """
    return await _post_json(
        "/search/data-providers",
        {
            "q": query,
            "limit": max(1, min(int(limit), 100)),
            "offset": max(0, int(offset)),
        },
    )


@mcp.tool()
async def search_journals(query: str, limit: int = 25, offset: int = 0) -> dict:
    """Search CORE's journal registry.

    Args:
        query: Free-text search over journal titles/ISSNs.
        limit: Results per page (1-100, default 25).
        offset: Pagination offset (default 0).

    Returns: dict with totalHits and results[] — each entry has ISSN list,
        title, publisher, subjects, and open-access status.
    """
    return await _post_json(
        "/search/journals",
        {
            "q": query,
            "limit": max(1, min(int(limit), 100)),
            "offset": max(0, int(offset)),
        },
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
