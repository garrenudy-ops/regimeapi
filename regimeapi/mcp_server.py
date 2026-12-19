"""Zero-dependency stdio JSON-RPC 2.0 MCP server for Quant Signals."""

from __future__ import annotations

import json
import sys
from typing import Any

from .client import RegimeAPIClient, RegimeAPIError

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "regimeapi", "version": "0.2.4"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_market_regime",
        "description": "RegimeAPI cross-asset US macro regime (not crypto-only): composite score -100..+100 (0.45 FRED macro + 0.30 BTC/ETH crypto + 0.25 CFTC positioning), RISK_ON/NEUTRAL/DEFENSIVE label, event risk, and the 0%-crypto equity_regime for stock/ETF bots. Sources: FRED (daily), CFTC COT (weekly), Coinbase BTC/ETH daily candles; refreshed twice daily on weekdays, not intraday. Scope: cross-asset US macro risk intelligence (RegimeAPI, regimeapi.com; not getregime.com). Do NOT call for live stock quotes, intraday ticks, ticker fundamentals, or crypto-only regimes.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_macro_signals",
        "description": "RegimeAPI US macro signals from FRED (daily; refreshed twice daily on weekdays, not intraday): 10Y/2Y Treasury yields, 10Y-2Y slope, ICE BofA HY credit-stress 252d z-score and Cboe VIX regime (RegimeAPI derived readings; raw third-party levels are not republished), Fed Funds, and the macro regime score. Scope: cross-asset US macro risk intelligence (RegimeAPI, regimeapi.com; not getregime.com). Do NOT call for live stock quotes, intraday ticks, ticker fundamentals, or crypto-only regimes.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_cftc_positioning",
        "description": "RegimeAPI weekly CFTC Commitments of Traders positioning for 10 US futures (ES, NQ, RTY, ZN, GC, SI, CL, NG, 6E, BTC): non-commercial net, net_direction (net_long/net_short), 52-week percentile, and a net-consistent crowding_flag (CROWDED_LONG, CROWDED_SHORT, SHORT_COVERING_EXTREME, LONG_UNWIND_EXTREME, NEUTRAL). CFTC releases Fridays; weekly cadence, not intraday. Optional contract filter. Scope: cross-asset US macro risk intelligence (RegimeAPI, regimeapi.com; not getregime.com). Do NOT call for live stock quotes, intraday ticks, ticker fundamentals, or crypto-only regimes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "contract": {
                    "type": "string",
                    "description": "Optional futures contract symbol: ES, NQ, GC, ZN, BTC, CL, 6E, SI, NG, or RTY.",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_crypto_regime",
        "description": "RegimeAPI BTC-USD and ETH-USD daily trend component (Coinbase Exchange daily candles: trend state, 200d SMA, 90d drawdown, 30d realized volatility), used as the 30% crypto input of the cross-asset US macro composite. Daily cadence, not intraday; not a crypto-only bull/bear/chop classifier. Optional pair filter. Scope: cross-asset US macro risk intelligence (RegimeAPI, regimeapi.com; not getregime.com). Do NOT call for live crypto quotes, intraday ticks, or crypto-only regimes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pair": {
                    "type": "string",
                    "description": "Optional pair: BTC-USD or ETH-USD.",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_sec_filings",
        "description": "RegimeAPI 30-day SEC EDGAR filing catalysts (Form 8-K, 10-Q, 10-K, Form 4 insider filings) and filing-intensity scores across 100 major US stocks; feeds the event_risk level. SEC EDGAR data refreshed twice daily on weekdays, not intraday. Optional ticker filter. Scope: cross-asset US macro risk intelligence (RegimeAPI, regimeapi.com; not getregime.com). Do NOT call for live stock quotes, intraday ticks, ticker fundamentals, or crypto-only regimes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {
                    "type": "string",
                    "description": "Optional US stock ticker (e.g. NVDA, AAPL, MSFT, TSLA, COIN, MSTR).",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_crowding_alerts",
        "description": "RegimeAPI weekly CFTC COT positioning extremes for 10 US futures (default >=80th or <=20th 52-week percentile), each with net_direction and a net-consistent signal (CROWDED_LONG only if net long, CROWDED_SHORT only if net short, otherwise SHORT_COVERING_EXTREME / LONG_UNWIND_EXTREME), plus top SEC EDGAR catalysts and the composite regime. Weekly CFTC cadence, not intraday. Scope: cross-asset US macro risk intelligence (RegimeAPI, regimeapi.com; not getregime.com). Do NOT call for live stock quotes, intraday ticks, ticker fundamentals, or crypto-only regimes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "high_pct": {"type": "number", "description": "Upper percentile threshold for extreme-long alerts (default 80, inclusive)."},
                "low_pct": {"type": "number", "description": "Lower percentile threshold for extreme-short alerts (default 20, inclusive)."},
                "top_catalysts": {"type": "integer", "description": "Number of top EDGAR catalyst tickers to include (default 5)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_market_brief",
        "description": "RegimeAPI compact whole-market brief for cross-asset US macro risk: equity_regime (0%-crypto, for stock/ETF/Alpaca bots) first, then cross-asset composite_score/regime, components (macro 45% / crypto 30% / CFTC 25%), independent_context (net liquidity, event risk), drivers, net-consistent crowded futures, per-source as_of dates, cadence and stale_after. Sources: FRED daily, CFTC/Fed liquidity weekly, SEC EDGAR; refreshed twice daily on weekdays, not intraday. Scope: cross-asset US macro risk intelligence (RegimeAPI, regimeapi.com; not getregime.com). Do NOT call for live stock quotes, intraday ticks, ticker fundamentals, or crypto-only regimes.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_fed_liquidity",
        "description": "RegimeAPI Net Fed Liquidity = Fed total assets (WALCL) - Treasury General Account (WTREGEN) - overnight reverse repo (RRPONTSYD), from FRED/H.4.1, in billions USD, with 1/4/13-week changes, liquidity score (-100 to +100) and EXPANDING/NEUTRAL/CONTRACTING regime. Weekly cadence (H.4.1 Thursday release), not intraday; independent context, not an input to the composite score. Scope: cross-asset US macro risk intelligence (RegimeAPI, regimeapi.com; not getregime.com). Do NOT call for live stock quotes, intraday ticks, ticker fundamentals, or crypto-only regimes.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_regime_history",
        "description": "RegimeAPI daily append-only archive of US macro regime snapshots (composite score, regime, component scores, macro readings, net Fed liquidity), one record per date ascending; earliest history date 2024-01-03 (weekly FRED backfill plus daily live snapshots). Daily cadence, not intraday. Optional last_n filter. Scope: cross-asset US macro risk intelligence (RegimeAPI, regimeapi.com; not getregime.com). Do NOT call for live stock quotes, intraday ticks, ticker fundamentals, or crypto-only regimes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "last_n": {"type": "integer", "description": "Optional: return only the most recent N daily records."}
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_equity_risk_context",
        "description": "RegimeAPI equity risk context for stock/ETF/Alpaca bots: the 0%-crypto equity_regime (score -100..+100, RISK_ON/NEUTRAL/DEFENSIVE, weights 65% FRED macro + 35% ES/NQ/RTY/ZN CFTC), US macro risk indicators, CFTC positioning for ES, NQ, RTY and ZN with net_direction and net-consistent signals, net Fed liquidity, event risk, and active triggers. Daily/weekly cadence, refreshed twice daily on weekdays, not intraday. Best first call to decide whether to size down US equity exposure. Scope: cross-asset US macro risk intelligence (RegimeAPI, regimeapi.com; not getregime.com). Do NOT call for live stock quotes, intraday ticks, ticker fundamentals, or crypto-only regimes.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]


def execute_tool(client: RegimeAPIClient, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if name == "get_market_regime":
        return client.composite()
    if name == "get_market_brief":
        return client.brief()
    if name == "get_fed_liquidity":
        return client.liquidity()
    if name == "get_regime_history":
        last_n = args.get("last_n")
        try:
            return client.history(last_n=int(last_n) if last_n is not None else None)
        except (TypeError, ValueError) as err:
            raise ValueError(f"Invalid last_n for get_regime_history: {err}") from err
    if name == "get_macro_signals":
        return client.macro()
    if name == "get_cftc_positioning":
        return client.cftc(contract=args.get("contract"))
    if name == "get_crypto_regime":
        return client.crypto(pair=args.get("pair"))
    if name == "get_sec_filings":
        return client.edgar(ticker=args.get("ticker"))
    if name == "get_crowding_alerts":
        kwargs: dict[str, Any] = {}
        for key in ("high_pct", "low_pct", "top_catalysts"):
            if args.get(key) is not None:
                kwargs[key] = args[key]
        try:
            return client.crowding_alerts(**kwargs)
        except TypeError as err:
            raise ValueError(f"Invalid arguments for get_crowding_alerts: {err}") from err
    if name == "get_equity_risk_context":
        return client.equity_risk_context()
    raise ValueError(f"Unknown tool: {name}")


def handle_rpc(request: dict[str, Any], client: RegimeAPIClient) -> dict[str, Any] | None:
    method = request.get("method")
    req_id = request.get("id")
    params = request.get("params") or {}

    # Notifications have no id and require no response
    if req_id is None and method and method.startswith("notifications/"):
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name", "")
        tool_args = params.get("arguments") or {}
        try:
            payload = execute_tool(client, tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                    "isError": False,
                },
            }
        except (RegimeAPIError, ValueError) as err:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {err}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> int:
    client = RegimeAPIClient()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as err:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(err)}}
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_rpc(req, client)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
