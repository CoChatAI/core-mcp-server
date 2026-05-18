# CORE MCP Server

An [MCP](https://modelcontextprotocol.io/) server exposing the [CORE v3 API](https://api.core.ac.uk/) — the world's largest aggregator of open-access research, with 431M+ work records and 46M+ full texts across every discipline. Best for cross-disciplinary discovery and finding open versions of paywalled papers.

Built by [CoChat](https://cochat.ai). MIT-licensed.

## What you get

| Tool | Purpose |
| --- | --- |
| `search_works` | Search the full-text + metadata index with field qualifiers and scroll pagination |
| `get_work` | Full metadata for one CORE work (title, authors, DOI, full text, citations) |
| `download_work` | Resolve the PDF download URL (does not proxy bytes — returns a URL) |
| `discover` | DOI → CORE work lookup |
| `search_data_providers` | Search CORE's registry of repositories/data providers |
| `search_journals` | Search CORE's journal registry |

## Install & run

Requires Python 3.10+ and a CORE API key (free tier; sign up at <https://core.ac.uk/services/api>).

```bash
git clone https://github.com/CoChatAI/core-mcp-server.git
cd core-mcp-server
uv venv && . .venv/bin/activate
uv pip install .

export MCP_API_CORE_KEY=your-key-here
python server.py
```

Or via `uvx`:

```bash
MCP_API_CORE_KEY=your-key-here \
  uvx --from git+https://github.com/CoChatAI/core-mcp-server core-mcp-server
```

## Configuration

Env-var names follow the CoChat `MCP_API_<TEMPLATE>_<FIELD>` convention (mirrors `MCP_OAUTH_<TEMPLATE>_<FIELD>` for OAuth-based MCPs). Legacy `CORE_*` names are still honored for backward compatibility but new deployments should use the prefixed names.

| Env var | Default | Purpose |
| --- | --- | --- |
| `MCP_API_CORE_KEY` | _(unset)_ | Preferred. Per-session API key — used first when set. |
| `MCP_API_CORE_DEFAULT_KEY` | _(unset)_ | Fallback. Container-level key used when `MCP_API_CORE_KEY` is empty. |
| `CORE_API_KEY` | _(unset)_ | Legacy alias for `MCP_API_CORE_KEY`. |
| `CORE_DEFAULT_API_KEY` | _(unset)_ | Legacy alias for `MCP_API_CORE_DEFAULT_KEY`. |
| `USER_AGENT` | `CoChat CORE MCP (hello@cochat.ai)` | Sent on every request |
| `HTTP_TIMEOUT` | `30` | Seconds before HTTP requests time out |

The two-key arrangement is how this server is deployed inside the [CoChat stdio-to-stream MCP proxy](https://github.com/CoChatAI/stdio-to-stream-mcp-proxy): the proxy injects `MCP_API_CORE_KEY` per-session when a user supplies their own key via bearer auth, and falls back to a shared `MCP_API_CORE_DEFAULT_KEY` baked into the sidecar otherwise. If you run the server standalone, just set `MCP_API_CORE_KEY`.

If no key is found at all the server exits at startup with a clear error.

## Example

```python
# tools/call: search_works
{"query": "transformer architecture attention", "limit": 5, "sort": "citationCount:desc"}

# tools/call: download_work
{"core_id": 12345678}
# → {"core_id": "12345678", "download_url": "https://core.ac.uk/.../paper.pdf"}
```

## Rate limits

CORE rate-limits anonymous traffic aggressively (~1 batch / 5 single requests per 10 seconds). A free registered API key gets a larger bucket. For heavy traffic (TDM / bulk downloads), CORE offers a paid Membership — see <https://core.ac.uk/membership>.

## Smoke tests

```bash
uv pip install -r requirements-dev.txt
export CORE_API_KEY=your-key-here
pytest tests/ -v
```

Tests are marked `@pytest.mark.live` so CI can opt out (`pytest -m "not live"`).

## License

MIT — see [LICENSE](LICENSE).
