# RegimeAPI — Python SDK & 9-Tool MCP Server

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-garrenudy-ops-regimeapi-4ee52fa8/badge.svg)](https://www.tensorblock.co/mcp/servers/github-garrenudy-ops-regimeapi-4ee52fa8)

[![PyPI](https://img.shields.io/pypi/v/regimeapi)](https://pypi.org/project/regimeapi/)
[![Glama](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi/badge)](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi)
[![Live API & MCP Health](https://github.com/garrenudy-ops/regimeapi/actions/workflows/uptime-check.yml/badge.svg)](https://github.com/garrenudy-ops/regimeapi/actions/workflows/uptime-check.yml)

Zero-dependency Python SDK and Model Context Protocol (MCP) server for **[RegimeAPI](https://regimeapi.com/)**, a free, zero-auth, cross-asset market regime JSON API for AI agents and quants. Signals are refreshed daily from legally redistributable public data: FRED macro series, Net Fed Liquidity (Fed H.4.1), CFTC Commitments of Traders (COT) for 10 futures, Coinbase Exchange BTC/ETH candles, and SEC EDGAR filings for 100 S&P 100 stocks.

**Official MCP Registry name:** `io.github.garrenudy-ops/regimeapi`

## Links
- Website & dashboard: https://regimeapi.com/
- Methodology, exact formulas, point-in-time rules & live source health: https://regimeapi.com/methodology/
- Compact AI brief (<500 tokens): https://regimeapi.com/v1/brief
- PyPI package: https://pypi.org/project/regimeapi/
- OpenAPI 3.1 spec: https://regimeapi.com/openapi.json
- LLM docs: https://regimeapi.com/llms.txt and https://regimeapi.com/llms-full.txt
- Hosted Remote MCP (Streamable HTTP): https://regimeapi.com/mcp
- MCP discovery: https://regimeapi.com/.well-known/mcp.json and https://regimeapi.com/.well-known/mcp/server.json

## Features
- **Zero runtime dependencies** (pure Python standard library `urllib`).
- **Cross-asset coverage**: Composite Market Regime, US Macro (FRED), Net Fed Liquidity (`/v1/liquidity`), CFTC COT Positioning for ES, NQ, ZN, GC, BTC, CL, 6E, SI, NG, RTY, Crypto Regime (BTC & ETH), SEC EDGAR Form 4 / 8-K / 10-Q / 10-K catalysts across 100 S&P 100 stocks, 2-year history with percentile ranks (`/v1/history`), deterministic triggers (`/v1/triggers`), and a compact AI brief (`/v1/brief`).
- **Built-in stdio MCP Server** (`regimeapi-mcp`) with 9 tools, ready for Cursor, Claude Desktop, and other MCP clients.
- **Documented methodology**: every weight and threshold is published at https://regimeapi.com/methodology/.

## Installation

```bash
pip install regimeapi
```

## Python Quickstart

```python
from regimeapi import RegimeAPIClient

client = RegimeAPIClient()  # defaults to https://regimeapi.com

regime = client.composite()
print(regime["composite_regime_score"], regime["composite_regime_label"])

brief = client.brief()  # whole-market picture in one tiny response
print(brief["composite_score"], brief["regime"], brief["net_liquidity_usd_b"])

macro = client.macro()
print("HY OAS bps:", macro["credit_spreads"]["hy_oas_bps"])

btc_cot = client.cftc(contract="BTC")
print("CME Bitcoin 52w pct:", btc_cot["percentile_52w"], btc_cot["crowding_flag"])

nvda = client.edgar(ticker="NVDA")
print("NVDA 30d filings:", nvda["counts_30d"])

liq = client.liquidity()
print("Net Fed Liquidity $B:", liq["net_liquidity_usd_b"], liq["liquidity_regime"])

hist = client.history(last_n=5)
print("History records:", hist["count"])
```

## MCP Server Setup (Cursor / Claude Desktop)

```bash
uvx --from regimeapi regimeapi-mcp
```

Add the following to your MCP client configuration (e.g., `.cursor/mcp.json` or `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "regimeapi": {
      "command": "uvx",
      "args": ["--from", "regimeapi", "regimeapi-mcp"]
    }
  }
}
```

### Exposed MCP Tools (9)
- `get_market_regime` — Composite cross-asset market regime score (-100 to +100), label, and event risk level.
- `get_market_brief` — Compact whole-market brief (<500 tokens): composite regime, macro summary, net Fed liquidity, crowded futures, crypto regime, top 3 SEC EDGAR catalysts.
- `get_macro_signals` — FRED 10Y/2Y yields, HY OAS credit spreads & 252d z-score, VIX, and Fed Funds rate.
- `get_fed_liquidity` — Net Fed Liquidity (WALCL - TGA - ON RRP, billions USD), 4-week and 13-week changes, liquidity score and EXPANDING / NEUTRAL / CONTRACTING regime.
- `get_cftc_positioning` — CFTC COT non-commercial & TFF leveraged-fund positioning (optional `contract`: `ES`, `NQ`, `ZN`, `GC`, `BTC`, `CL`, `6E`, `SI`, `NG`, `RTY`).
- `get_crowding_alerts` — CFTC COT contracts at positioning extremes (52-week percentile >= 80th or <= 20th), plus the top SEC EDGAR catalyst tickers and the composite market regime.
- `get_crypto_regime` — BTC-USD & ETH-USD trend state, 200d SMA, 90d drawdown, and 30d realized volatility.
- `get_sec_filings` — 30-day SEC EDGAR Form 8-K, 10-Q, 10-K, and Form 4 insider catalysts across 100 S&P 100 US stocks (optional `ticker` filter, e.g. `NVDA`).
- `get_regime_history` — 2-year+ historical FRED macro/liquidity archive with 2Y percentile ranks, regime distributions, and daily live snapshots (optional `last_n`).

## Hosted Remote MCP (Streamable HTTP)

No install needed: connect any MCP client that supports remote servers to:

```text
https://regimeapi.com/mcp
```

```json
{
  "mcpServers": {
    "regimeapi": {
      "url": "https://regimeapi.com/mcp"
    }
  }
}
```

The hosted endpoint is zero-auth and stateless, and exposes the same 9 tools, arguments, and outputs as the local stdio server (`uvx --from regimeapi regimeapi-mcp`). A `GET` on the URL returns endpoint metadata. Send JSON-RPC 2.0 over `POST`:

```bash
curl -s -X POST https://regimeapi.com/mcp -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## Rate Limits, Freshness & Fallback

- **Rate limits & hosting:** All `/v1/*` JSON endpoints are pre-generated static files served from Netlify's global CDN, with no API key and no key-based throttling. Reasonable automated polling is welcome without authentication. `https://regimeapi.com/mcp` is a stateless, zero-auth Streamable HTTP serverless function backed by those same CDN endpoints.
- **Freshness:** The site is rebuilt on weekdays around 7:30 AM Mountain Time (14:30 UTC during standard time). CFTC COT positioning updates weekly (Friday release). Every payload includes `generated_at` and/or `as_of` timestamps, so bots can check freshness and fall back defensively (for example, to conservative sizing or their own FRED/EDGAR data) if data is stale or a request fails.
- **Monitoring:** Automated checks of `/v1/brief`, `/v1/composite`, `/v1/health`, and `/mcp` run every 6 hours in [GitHub Actions](https://github.com/garrenudy-ops/regimeapi/actions/workflows/uptime-check.yml). Live monitoring started December 19, 2026. No historical uptime percentage or SLA is claimed.

## REST API (no key, CORS *)

```bash
curl -s https://regimeapi.com/v1/brief
```

| Endpoint | Description |
| --- | --- |
| https://regimeapi.com/v1/brief | Compact whole-market brief for LLMs |
| https://regimeapi.com/v1/composite | Composite cross-asset regime score |
| https://regimeapi.com/v1/macro | FRED macro regime |
| https://regimeapi.com/v1/liquidity | Net Fed Liquidity |
| https://regimeapi.com/v1/cftc | CFTC COT positioning, 10 futures |
| https://regimeapi.com/v1/crypto | BTC/ETH crypto regime |
| https://regimeapi.com/v1/edgar | SEC EDGAR catalysts, 100 S&P 100 stocks |
| https://regimeapi.com/v1/history | 2-year history and percentiles |
| https://regimeapi.com/v1/triggers | Deterministic regime/threshold triggers |

## Examples

Ready-to-run files in [`examples/`](examples/):

- [`examples/claude_desktop_config.json`](examples/claude_desktop_config.json) — MCP config for Claude Desktop, Cursor, and Windsurf (`uvx --from regimeapi regimeapi-mcp`).
- [`examples/openai_agents_tool.py`](examples/openai_agents_tool.py) — fetches the compact `https://regimeapi.com/v1/brief` as a plain function tool (standard library only); `--agents` connects the 9-tool MCP server to the OpenAI Agents SDK.
- [`examples/regime_filter_backtest.py`](examples/regime_filter_backtest.py) — pulls `/v1/history` and `/v1/triggers` to list regime transitions (RISK_ON / NEUTRAL / DEFENSIVE), time spent in each regime, 2Y percentiles, and current CFTC crowding alerts. Descriptive only; no strategy returns.

MCP setup guide and 9-tool reference: https://regimeapi.com/mcp-server/

## Glama MCP Server Listing

Browse tools, inspect the server score, or test online via [MCP Inspector](https://glama.ai/mcp/inspector) on the [Glama listing for regimeapi](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi).

Public-data research; not investment advice.

<!-- mcp-name: io.github.garrenudy-ops/regimeapi -->
