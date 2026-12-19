# regimeapi — Quant Signals Python SDK & MCP Server

[![Glama](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi/badge)](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi)

Zero-dependency Python SDK and Model Context Protocol (MCP) server for **[Quant Signals](https://regimeapi.com/)** — daily-refreshed, legally redistributable quantitative market signals derived from FRED, CFTC Commitments of Traders (COT), Coinbase Exchange spot data, and SEC EDGAR filings.

## Features
- **Zero runtime dependencies** (pure Python standard library `urllib`).
- **5 structured signal endpoints**: Composite Market Regime, US Macro (FRED), CFTC COT Positioning (ES, NQ, GC, ZN, BTC, CL, 6E, SI, NG, RTY), Crypto Spot Regime (BTC & ETH), and 30-ticker SEC EDGAR Form 4 / 8-K / 10-Q / 10-K catalysts.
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

## Glama MCP Server Listing

Browse tools, inspect the server score, or test online via [MCP Inspector](https://glama.ai/mcp/inspector) on the [Glama listing for regimeapi](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi).

## Live Dashboard & API Docs
- Dashboard: https://regimeapi.com/
- OpenAPI 3.1 Spec: https://regimeapi.com/v1/openapi.json
- LLM Snapshot: https://regimeapi.com/llms-full.txt
