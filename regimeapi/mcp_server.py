"""Zero-dependency stdio JSON-RPC 2.0 MCP server for Quant Signals."""

from __future__ import annotations

import json
import sys
from typing import Any

from .client import RegimeAPIClient, RegimeAPIError

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "regimeapi", "version": "0.2.1"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_market_regime",
        "description": "Get the live Composite Market Regime score (-100 to +100), regime label (RISK_ON / NEUTRAL / DEFENSIVE), event risk level, and cross-asset highlights.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_macro_signals",
        "description": "Get US Macro Regime signals from FRED: 10Y/2Y Treasury yields, yield curve slope, High-Yield OAS credit spreads & 252d z-score, VIX volatility, and Fed Funds rate.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_cftc_positioning",
        "description": "Get weekly CFTC Commitments of Traders (COT) institutional futures positioning and 52-week crowding percentiles. Optionally filter by contract symbol (ES, NQ, GC, ZN, BTC, CL, 6E, SI, NG, RTY).",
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
        "description": "Get Coinbase Exchange spot Crypto Regime signals for BTC-USD and ETH-USD (trend state, 200d SMA, 90d drawdown, 30d realized volatility). Optionally filter by pair.",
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
        "description": "Get 30-day SEC EDGAR Form 8-K, 10-Q, 10-K, and Form 4 insider filing catalysts across 100 S&P 100 stocks. Optionally filter by ticker (e.g. NVDA, AAPL, MSFT, MSTR).",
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
        "description": "Get CFTC COT crowding alerts: futures contracts (ES, NQ, GC, ZN, BTC, CL, 6E, SI, NG, RTY) whose 52-week non-commercial positioning percentile is at or above the 80th (extreme long) or at or below the 20th (extreme short), together with the top SEC EDGAR filing catalysts and the composite market regime.",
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
        "description": "Get the compact whole-market brief (under ~500 tokens): as_of, composite score and regime, macro summary (10Y-2Y, HY spread, VIX), net Fed liquidity with regime and 4-week change, crowded CFTC futures, crypto regime, and the top 3 SEC EDGAR catalysts. Best first call for a quick market picture.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_fed_liquidity",
        "description": "Get Net Fed Liquidity = Fed total assets (WALCL) - Treasury General Account (WTREGEN) - overnight reverse repo (RRPONTSYD), in billions USD, with 1/4/13-week changes, liquidity score (-100 to +100), regime (EXPANDING / NEUTRAL / CONTRACTING), source dates, citations, and 52-week history.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_regime_history",
        "description": "Get the daily append-only archive of regime snapshots (composite score, regime, component scores, macro readings, net Fed liquidity), one record per date sorted ascending. Optional last_n limits to the most recent N records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "last_n": {"type": "integer", "description": "Optional: return only the most recent N daily records."}
            },
            "additionalProperties": False,
        },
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
