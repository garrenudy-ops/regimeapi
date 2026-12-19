# regimeapi — Quant Signals Python SDK & MCP Server

[![Glama](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi/badge)](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi)

Zero-dependency Python SDK and Model Context Protocol (MCP) server for **[Quant Signals](https://regimeapi.com/)** — daily-refreshed, legally redistributable quantitative market signals derived from FRED, CFTC Commitments of Traders (COT), Coinbase Exchange spot data, and SEC EDGAR filings.

## Features
- **Zero runtime dependencies** (pure Python standard library `urllib`).
- **8 structured signal endpoints**: Composite Market Regime, US Macro (FRED), CFTC COT Positioning (ES, NQ, GC, ZN, BTC, CL, 6E, SI, NG, RTY), Crypto Spot Regime (BTC & ETH), 30-ticker SEC EDGAR Form 4 / 8-K / 10-Q / 10-K catalysts, **Net Fed Liquidity** (`/v1/liquidity`), a **compact AI brief** (`/v1/brief`, under ~500 tokens), and a **daily history archive** (`/v1/history`).
- **Built-in stdio MCP Server** (`regimeapi-mcp`) ready for Cursor, Claude Desktop, and Grok / AI-agent workflows.

## Installation

```bash
pip install -e .
```

## Python Quickstart

```python
from regimeapi import RegimeAPIClient

client = RegimeAPIClient()  # defaults to https://regimeapi.com

regime = client.composite()
print(regime["composite_regime_score"], regime["composite_regime_label"])

macro = client.macro()
print("HY OAS bps:", macro["credit_spreads"]["hy_oas_bps"])

btc_cot = client.cftc(contract="BTC")
print("CME Bitcoin 52w pct:", btc_cot["percentile_52w"], btc_cot["crowding_flag"])

nvda = client.edgar(ticker="NVDA")
print("NVDA 30d filings:", nvda["counts_30d"])

brief = client.brief()  # whole-market picture in one tiny response
print(brief["composite_score"], brief["regime"], brief["net_liquidity_usd_b"])

liq = client.liquidity()
print("Net Fed Liquidity $B:", liq["net_liquidity_usd_b"], liq["liquidity_regime"])

hist = client.history(last_n=5)
print("History records:", hist["count"])
```

## MCP Server Setup (Cursor / Claude Desktop / Grok)

Add the following to your MCP client configuration (e.g., `.cursor/mcp.json` or `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "regimeapi": {
      "command": "python3",
      "args": ["-m", "regimeapi.mcp_server"],
      "env": {
        "REGIMEAPI_BASE_URL": "https://regimeapi.com"
      }
    }
  }
}
```

### Exposed MCP Tools
- `get_market_regime` — Composite cross-asset market regime score (-100 to +100), label, and event risk level.
- `get_macro_signals` — FRED 10Y/2Y yields, HY OAS credit spreads & 252d z-score, VIX, and Fed Funds rate.
- `get_cftc_positioning` — CFTC COT non-commercial & TFF leveraged-fund positioning (optional `contract`: `ES`, `NQ`, `GC`, `ZN`, `BTC`, `CL`, `6E`, `SI`, `NG`, `RTY`).
- `get_crypto_regime` — BTC-USD & ETH-USD trend state, 200d SMA, 90d drawdown, and 30d realized volatility.
- `get_sec_filings` — 30-day SEC EDGAR Form 8-K, 10-Q, 10-K, and Form 4 insider catalysts across 30 liquid US equities (optional `ticker` filter, e.g. `NVDA`).
- `get_crowding_alerts` — CFTC COT contracts at positioning extremes (52-week percentile > 85th or < 15th), plus the top SEC EDGAR catalyst tickers and the composite market regime.
- `get_market_brief` — Compact whole-market brief (<500 tokens): composite regime, macro summary, net Fed liquidity, crowded futures, crypto regime, top 3 SEC EDGAR catalysts.
- `get_fed_liquidity` — Net Fed Liquidity (WALCL - TGA - ON RRP, billions USD), 4-week and 13-week changes, liquidity score and EXPANDING / NEUTRAL / CONTRACTING regime.
- `get_regime_history` — Daily append-only archive of regime snapshots (optional `last_n`).

## Glama MCP Server Listing

Browse tools, inspect the server score, or test online via [MCP Inspector](https://glama.ai/mcp/inspector) on the [Glama listing for regimeapi](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi).

## Live Dashboard & API Docs
- Dashboard: https://regimeapi.com/
- OpenAPI 3.1 Spec: https://regimeapi.com/v1/openapi.json
- LLM Snapshot: https://regimeapi.com/llms-full.txt
- Compact AI Brief: https://regimeapi.com/v1/brief
- Net Fed Liquidity: https://regimeapi.com/v1/liquidity (page: https://regimeapi.com/signals/fed-liquidity/)
- Daily History: https://regimeapi.com/v1/history
- MCP Discovery: https://regimeapi.com/.well-known/mcp.json

<!-- mcp-name: io.github.garrenudy-ops/regimeapi -->
