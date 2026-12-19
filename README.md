# RegimeAPI — Python SDK & 10-Tool MCP Server

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-garrenudy-ops-regimeapi-4ee52fa8/badge.svg)](https://www.tensorblock.co/mcp/servers/github-garrenudy-ops-regimeapi-4ee52fa8)

[![PyPI](https://img.shields.io/pypi/v/regimeapi)](https://pypi.org/project/regimeapi/)
[![Glama](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi/badge)](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi)
[![Live API & MCP Health](https://github.com/garrenudy-ops/regimeapi/actions/workflows/uptime-check.yml/badge.svg)](https://github.com/garrenudy-ops/regimeapi/actions/workflows/uptime-check.yml)

RegimeAPI (regimeapi.com) is a free, zero-auth cross-asset US macro risk intelligence API and MCP server for quantitative trading systems and AI agents. It combines FRED macroeconomic conditions, Net Fed Liquidity (H.4.1), CFTC Commitments of Traders positioning, SEC EDGAR filing catalysts, and BTC/ETH trend data into transparent, deterministic risk scores (-100 to +100) and a 0%-crypto equity regime — built to complement execution brokers like Alpaca, not replace intraday price feeds or crypto-only classifiers like getregime.com.

**RegimeAPI is the free macro & market-regime risk-filter layer for AI trading agents.** It is designed to **pair with** price-data and broker APIs such as **Alpaca, Finnhub, Tiingo, or LumiBot**. It does not replace stock price feeds or order execution: those tools supply prices and place orders, while RegimeAPI tells your agent what market regime it is trading in, so it can size down or sit out when conditions turn defensive.

Get the whole-market picture in one keyless call: [`GET https://regimeapi.com/v1/brief`](https://regimeapi.com/v1/brief). Or connect an MCP client straight to the zero-auth hosted remote MCP server at **https://regimeapi.com/mcp**.

This package is the zero-dependency Python SDK and Model Context Protocol (MCP) server for **[RegimeAPI](https://regimeapi.com/)**, a free, zero-auth, cross-asset market regime JSON API for AI agents and quants. Signals are built from legally redistributable public data: FRED macro series, Net Fed Liquidity (Fed H.4.1), CFTC Commitments of Traders (COT) for 10 futures, Coinbase Exchange BTC/ETH candles, and SEC EDGAR filings for 100 S&P 100 stocks.

**Starter example:** [Alpaca + RegimeAPI risk filter](examples/alpaca_regime_filter.py) (standard library only, dry-run by default). See [examples/README.md](examples/README.md).

**Official MCP Registry name:** `io.github.garrenudy-ops/regimeapi`

## Pricing & Free-Tier Limits

Matches the [pricing section on regimeapi.com](https://regimeapi.com/#pricing).

| Plan | Price | What you get |
| --- | --- | --- |
| **Free** | **$0/mo** | Public `/v1/brief` and daily snapshots, plus `/v1/history` (2-year archive & percentiles), `/v1/triggers`, and `/v1/edgar` (100 S&P 100 tickers). 10-tool Python SDK & MCP server: `pip install regimeapi` or `uvx --from regimeapi regimeapi-mcp`. CORS-enabled, zero auth, no API key, no sign-in. Includes the zero-auth hosted remote MCP at https://regimeapi.com/mcp. |
| **Builder** ("Popular for AI users") | **$9/mo** | Everything in Free. Setup help for the 2-year historical regime archive, with CSV exports prepared on request. Setup help for the 100-ticker SEC EDGAR catalyst feed. Regime-flip & crowding trigger setup: tell us which alerts you care about via hello@regimeapi.com. |
| **Pro** | **$29/mo** | Everything in Builder. Commercial & production team license. Custom SEC EDGAR ticker watchlists beyond the default 100 S&P 100 tickers. Daily morning regime brief & priority webhook support via hello@regimeapi.com. |

The public market regime API stays free and keyless, with no sign-in. Builder and Pro are monthly subscriptions for solo AI builders, traders, and teams that want hands-on setup and licensing on top of it. All public `/v1/*` JSON endpoints are served from a CDN with no key-based throttling (see [Rate Limits, Freshness & Fallback](#rate-limits-freshness--fallback)).

## Equity Regime Sleeve (0% Crypto)

`/v1/composite` (full object) and `/v1/brief` (compact summary) return **both**:

- the **cross-asset composite**: 45% FRED macro + 30% crypto + 25% CFTC positioning;
- a dedicated **0%-crypto `equity_regime`**: 65% FRED macro + 35% equity & rates CFTC positioning (ES, NQ, RTY, ZN), with `crypto_weight: 0.0`.

Stock and equity traders can use `equity_regime` so BTC/ETH volatility does not distort their equity risk filter. It is additive: the cross-asset composite fields are unchanged. Labels use the same thresholds (RISK_ON if score >= 20, DEFENSIVE if score <= -20, else NEUTRAL). Formula: https://regimeapi.com/methodology/#equity-regime

```json
"equity_regime": {"score": -24.6, "regime": "DEFENSIVE", "crypto_weight": 0.0}
```

## 20-Year Macro Benchmark (2006-2026) — honest results

[**`benchmarks/macro_20yr/`**](benchmarks/macro_20yr/) contains a reproducible, strictly lagged, zero-look-ahead benchmark of the macro regime on SPY from 2006 to 2026 (weekly rebalance, T-bill cash, 10 bps costs, 2-trading-day FRED lag): [`benchmark_20yr.py`](benchmarks/macro_20yr/benchmark_20yr.py), [`README.md`](benchmarks/macro_20yr/README.md) with all tables, and [`benchmark_20yr_report.json`](benchmarks/macro_20yr/benchmark_20yr_report.json).

- **It is a proxy for 2006-2023.** FRED serves ICE BofA HY OAS (`BAMLH0A0HYM2`) only from 2023-12-19, so the 20-year run substitutes Moody's `BAA10Y`; the proxy and the exact score agree on the daily label only ~61% of the time in 2024-2026.
- **Not a return predictor.** Documented 3-Tier (100/50/25) Sharpe 0.556 vs Buy & Hold 0.539, 200-day SMA (100/50) 0.597, and 12% vol-target 0.627. `DEFENSIVE` had the highest mean return (21.95%) and ~3x the volatility of `RISK_ON` (33.2% vs 11.7%), because crashes and violent rebounds both happen there.
- **A volatility / tail-risk overlay.** 3-Tier cut max drawdown from -55.2% (SPY) to -22.7%; a 50/50 3-Tier + 200-day SMA (100/0) hybrid reached -16.8% max drawdown with Sharpe 0.595 (3-Tier 100/50/0 was slightly lower at -16.3%, with lower return and Sharpe). On the exact 2024-2026 production score, Defensive-Cut (100/100/25 or 100/100/0) reached 0.99 Sharpe vs 0.79 Buy & Hold and 0.74 200-day SMA (100/50), but that is a short, mostly bullish sample and did not hold the same way over the 20-year proxy.

## Lagged S&P 500 Study (Risk / Volatility Sizing)

A descriptive study pairs the weekly FRED macro regime with the next week's S&P 500 return from FRED `SP500`: **154 weekly pairs, January 2024 to December 2026**, strictly lagged by 1 week (regime at week t, return from week t to week t+1), so there is no look-ahead.

| Regime at week t | Weeks | Annualized volatility (next week) | Deepest S&P 500 drawdown |
| --- | --- | --- | --- |
| `RISK_ON` | 86 | 10.37% | -4.88% |
| `NEUTRAL` | 45 | 15.45% | -8.87% |
| `DEFENSIVE` | 23 | 19.25% | -14.13% |

Read this as a **risk / volatility-sizing filter, not a return-prediction signal**. Sharp rebound weeks also fell inside `DEFENSIVE`, and DEFENSIVE had the highest mean weekly return in this sample. Caveats: the labels are the weekly FRED macro regime (historical CFTC and crypto inputs are not archived, so the study does not evaluate the cross-asset composite or `equity_regime`), values are latest-revised rather than point-in-time, and the sample is short. Full table and definitions: https://regimeapi.com/methodology/#sp500-study (machine-readable: `/v1/history` -> `sp500_regime_study`).

## Head-to-Head Baseline Benchmark (154 Weeks)

Strictly 1-week-lagged, reproducible comparison of RegimeAPI's **exact production weekly FRED macro regime**, used as a position-sizing filter, against Buy & Hold and three one-line baselines. **154 weekly pairs**, regime weeks 2024-01-03 to 2026-12-09, forward weeks ending 2026-12-16. Each signal at week t sets the exposure held from close(t) to close(t+1).

**S&P 500 (FRED `SP500`)**

| Strategy | CAGR % | Ann. vol % | Max drawdown % | Sharpe (xs DFF) | Calmar |
| --- | --- | --- | --- | --- | --- |
| **RegimeAPI 3-Tier (1.0 / 0.5 / 0.25)** | 8.02 | 8.96 | **-7.94** | 0.42 | 1.01 |
| Buy & Hold | 14.21 | 13.53 | -14.13 | 0.73 | 1.01 |
| Baseline: VIX > 20 -> 0.25 | 7.47 | 10.67 | -10.73 | 0.32 | 0.70 |
| Baseline: 10Y-2Y < 0 -> 0.25 | 9.37 | 11.78 | -14.13 | 0.45 | 0.66 |
| Baseline: Index < 200-day SMA -> 0.25 | 12.81 | 12.25 | -10.19 | 0.69 | 1.26 |

**Honest read:** RegimeAPI 3-Tier had the **smallest max drawdown (-7.94% vs -14.13% Buy & Hold)** and the lowest volatility. It beat `VIX > 20` on Sharpe and Calmar. Against `10Y-2Y < 0` it won on Calmar and drawdown but had a slightly lower Sharpe (0.42 vs 0.45). The **200-day SMA baseline led CAGR, Sharpe, and Calmar** among the filters, and Buy & Hold had the highest CAGR and Sharpe, in this 2024-2026 bull-market sample. On the NASDAQ Composite, RegimeAPI 3-Tier again had the smallest max drawdown (-11.95% vs -18.69% Buy & Hold).

Caveats: FRED publishes the ICE BofA high-yield spread (`BAMLH0A0HYM2`) only from Dec 19, 2023, so the exact-formula study starts Jan 2024. The sample is mostly a bull market. The labels are the weekly macro regime only (historical CFTC and crypto inputs are not archived), and the regime is a risk / volatility sizing filter, not a return prediction. Uninvested cash earns 0%; no transaction costs.

Reproduce from public FRED CSVs (standard library only): [`examples/benchmark_baselines.py`](examples/benchmark_baselines.py) (`python3 examples/benchmark_baselines.py --check`). Full S&P 500 + NASDAQ tables, rules, and limitations: https://regimeapi.com/methodology/#baseline-benchmark (`methodology_version: 1.0.0`).

## Hosted Remote MCP (Zero-Auth)

Connect any MCP client that supports remote servers, with no local install and no API key:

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

The hosted endpoint is Streamable HTTP (JSON-RPC 2.0 over `POST`), zero-auth, and stateless. It exposes the same 10 tools, arguments, and outputs as the local stdio server (`uvx --from regimeapi regimeapi-mcp`), and works with Claude, Cursor, ChatGPT/MCP clients, and others that support remote MCP servers. A `GET` on the URL returns endpoint metadata.

```bash
curl -s -X POST https://regimeapi.com/mcp -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## Links
- Website & dashboard: https://regimeapi.com/
- Pricing: https://regimeapi.com/#pricing
- Methodology, exact formulas, point-in-time rules & live source health: https://regimeapi.com/methodology/
- Compact AI brief (about 1,000 tokens): https://regimeapi.com/v1/brief
- PyPI package: https://pypi.org/project/regimeapi/
- OpenAPI 3.1 spec: https://regimeapi.com/openapi.json
- LLM docs: https://regimeapi.com/llms.txt and https://regimeapi.com/llms-full.txt
- Hosted Remote MCP (Streamable HTTP): https://regimeapi.com/mcp
- MCP discovery: https://regimeapi.com/.well-known/mcp.json and https://regimeapi.com/.well-known/mcp/server.json
- Alpaca + RegimeAPI risk-filter starter: [examples/alpaca_regime_filter.py](examples/alpaca_regime_filter.py)

## Features
- **Zero runtime dependencies** (pure Python standard library `urllib`).
- **Cross-asset coverage**: Composite Market Regime, 0%-crypto Equity Regime (`equity_regime`), US Macro (FRED), Net Fed Liquidity (`/v1/liquidity`), CFTC COT Positioning for ES, NQ, ZN, GC, BTC, CL, 6E, SI, NG, RTY, Crypto Regime (BTC & ETH), SEC EDGAR Form 4 / 8-K / 10-Q / 10-K catalysts across 100 S&P 100 stocks, 2-year history with percentile ranks (`/v1/history`), deterministic triggers (`/v1/triggers`), and a compact AI brief (`/v1/brief`).
- **Built-in stdio MCP Server** (`regimeapi-mcp`) with 10 tools, ready for Cursor, Claude Desktop, and other MCP clients.
- **Hosted remote MCP** at https://regimeapi.com/mcp with the same 10 tools, no install.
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
print(regime["equity_regime"])  # 0%-crypto equity sleeve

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

For the hosted remote server, see [Hosted Remote MCP (Zero-Auth)](#hosted-remote-mcp-zero-auth). To run the local stdio server:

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
- `get_market_regime` — Composite cross-asset market regime score (-100 to +100), label, and event risk level, plus the 0%-crypto `equity_regime`.
- `get_market_brief` — Compact whole-market brief (about 1,000 tokens): composite regime, `equity_regime`, macro summary, net Fed liquidity, crowded futures, crypto regime, top 3 SEC EDGAR catalysts.
- `get_macro_signals` — FRED 10Y/2Y yields, HY OAS credit spreads & 252d z-score, VIX, and Fed Funds rate.
- `get_fed_liquidity` — Net Fed Liquidity (WALCL - TGA - ON RRP, billions USD), 4-week and 13-week changes, liquidity score and EXPANDING / NEUTRAL / CONTRACTING regime.
- `get_cftc_positioning` — CFTC COT non-commercial & TFF leveraged-fund positioning (optional `contract`: `ES`, `NQ`, `ZN`, `GC`, `BTC`, `CL`, `6E`, `SI`, `NG`, `RTY`).
- `get_crowding_alerts` — CFTC COT contracts at positioning extremes (52-week percentile >= 80th or <= 20th), plus the top SEC EDGAR catalyst tickers and the composite market regime.
- `get_crypto_regime` — BTC-USD & ETH-USD trend state, 200d SMA, 90d drawdown, and 30d realized volatility.
- `get_sec_filings` — 30-day SEC EDGAR Form 8-K, 10-Q, 10-K, and Form 4 insider catalysts across 100 S&P 100 US stocks (optional `ticker` filter, e.g. `NVDA`).
- `get_regime_history` — 2-year+ historical FRED macro/liquidity archive with 2Y percentile ranks, regime distributions, and daily live snapshots (optional `last_n`).
- `get_equity_risk_context` — For stock/ETF/Alpaca bots: the 0%-crypto `equity_regime`, US macro risk indicators, CFTC positioning for ES, NQ, RTY and ZN (with `net_direction` and net-consistent `signal`), net Fed liquidity / event-risk context, and active triggers.

## Rate Limits, Freshness & Fallback

- **Rate limits & hosting:** All `/v1/*` JSON endpoints are pre-generated static files served from Netlify's global CDN, with no API key and no key-based throttling. Reasonable automated polling is welcome without authentication. `https://regimeapi.com/mcp` is a stateless, zero-auth Streamable HTTP serverless function backed by those same CDN endpoints.
- **Freshness:** The site is rebuilt twice daily on weekdays, around 7:30 AM and 2:30 PM Mountain Time (14:30 and 21:30 UTC during standard time), to capture fresh SEC EDGAR filings and BTC/ETH moves. FRED macro updates daily; Fed liquidity and CFTC COT positioning update weekly (CFTC Friday release). Every payload includes `generated_at` and/or `as_of` timestamps, so bots can check freshness and fall back defensively (for example, to conservative sizing or their own FRED/EDGAR data) if data is stale or a request fails.
- **Monitoring:** Automated checks of `/v1/brief`, `/v1/composite`, `/v1/health`, and `/mcp` run every 6 hours in [GitHub Actions](https://github.com/garrenudy-ops/regimeapi/actions/workflows/uptime-check.yml). Live monitoring started December 19, 2026. No historical uptime percentage or SLA is claimed.

## REST API (no key, CORS *)

```bash
curl -s https://regimeapi.com/v1/brief
```

| Endpoint | Description |
| --- | --- |
| https://regimeapi.com/v1/brief | Compact whole-market brief for LLMs, including `equity_regime` |
| https://regimeapi.com/v1/composite | Composite cross-asset regime score, plus the 0%-crypto `equity_regime` |
| https://regimeapi.com/v1/macro | FRED macro regime |
| https://regimeapi.com/v1/liquidity | Net Fed Liquidity |
| https://regimeapi.com/v1/cftc | CFTC COT positioning, 10 futures |
| https://regimeapi.com/v1/crypto | BTC/ETH crypto regime |
| https://regimeapi.com/v1/edgar | SEC EDGAR catalysts, 100 S&P 100 stocks |
| https://regimeapi.com/v1/history | 2-year history and percentiles, plus `sp500_regime_study` |
| https://regimeapi.com/v1/triggers | Deterministic regime/threshold triggers |

## Examples

Ready-to-run files in [`examples/`](examples/) (overview: [examples/README.md](examples/README.md)):

- [**`examples/alpaca_regime_filter.py`**](examples/alpaca_regime_filter.py) — **Alpaca + RegimeAPI risk filter.** Reads `equity_regime` from `/v1/brief` (falls back to the cross-asset composite, then to conservative sizing), maps RISK_ON / NEUTRAL / DEFENSIVE to 1.0x / 0.5x / 0.25x target allocation, and checks a stock/ETF position size. Dry-run by default with no Alpaca keys; with `ALPACA_API_KEY` + `ALPACA_SECRET_KEY` it reads your Alpaca **paper** account, and it places a paper order only with `--submit`. Standard library only.
- [`examples/claude_desktop_config.json`](examples/claude_desktop_config.json) — MCP config for Claude Desktop, Cursor, and Windsurf (`uvx --from regimeapi regimeapi-mcp`).
- [`examples/openai_agents_tool.py`](examples/openai_agents_tool.py) — fetches the compact `https://regimeapi.com/v1/brief` as a plain function tool (standard library only); `--agents` connects the 10-tool MCP server to the OpenAI Agents SDK.
- [`examples/regime_filter_backtest.py`](examples/regime_filter_backtest.py) — pulls `/v1/history` and `/v1/triggers` to list regime transitions (RISK_ON / NEUTRAL / DEFENSIVE), time spent in each regime, 2Y percentiles, and current CFTC crowding alerts. This example only inspects history; for strategy returns, see the reproducible 20-year benchmark in [`benchmarks/macro_20yr/`](benchmarks/macro_20yr/).

MCP setup guide and 10-tool reference: https://regimeapi.com/mcp-server/

## Glama MCP Server Listing

Browse tools, inspect the server score, or test online via [MCP Inspector](https://glama.ai/mcp/inspector) on the [Glama listing for regimeapi](https://glama.ai/mcp/servers/garrenudy-ops/regimeapi).

Public-data research; not investment advice.

<!-- mcp-name: io.github.garrenudy-ops/regimeapi -->


## Alpaca / stock-bot equity risk context (0% crypto)

Stock and ETF bots should read `equity_regime` (0% crypto), not the cross-asset `composite_score`, which includes a 30% BTC/ETH crypto component. Via MCP, call `get_equity_risk_context`; via the SDK:

```python
from regimeapi import RegimeAPIClient

client = RegimeAPIClient()  # https://regimeapi.com, no API key
ctx = client.equity_risk_context()
eq = ctx["equity_regime"]
print(eq["score"], eq["regime"])  # 0%-crypto equity regime, -100..+100
for pos in ctx["equity_treasury_cftc_positioning"]:  # ES, NQ, RTY, ZN
    print(pos["contract"], pos["noncomm_net"], pos["net_direction"], pos["percentile_52w"], pos["signal"])

# Example risk-context rule (illustrative only; not a backtested strategy):
# if eq["regime"] == "DEFENSIVE": scale target position size down; otherwise keep normal sizing.
```

RegimeAPI is refreshed twice daily on weekdays and is not an intraday price feed. Check `as_of`, per-source `source_as_of`, and `stale_after` before acting. Research signals only, not investment advice.
