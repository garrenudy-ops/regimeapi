"""Unit tests for regimeapi Python SDK and stdio MCP server."""

from __future__ import annotations

import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SDK_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = SDK_ROOT.parent
if str(SDK_ROOT) not in sys.path:
    sys.path.insert(0, str(SDK_ROOT))

import regimeapi
from regimeapi import RegimeAPIClient, RegimeAPIError
from regimeapi.mcp_server import handle_rpc

SITE_V1 = PROJECT_ROOT / "site" / "v1"


class _StaticV1Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        name = self.path.lstrip("/")
        if name.startswith("v1/"):
            file_path = SITE_V1 / name[3:]
            if file_path.exists():
                body = file_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
        self.send_response(404)
        self.end_headers()


class TestRegimeAPISDKAndMCP(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _StaticV1Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.client = RegimeAPIClient(base_url=f"http://127.0.0.1:{cls.port}")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_client_all_endpoints_and_filters(self) -> None:
        comp = self.client.composite()
        self.assertEqual(comp["schema_version"], "1.0")
        self.assertIn("composite_regime_score", comp)

        macro = self.client.macro()
        self.assertIn("yield_curve", macro)

        cftc_all = self.client.cftc()
        self.assertIn("ES", cftc_all["contracts"])
        btc_cot = self.client.cftc(contract="btc")
        self.assertEqual(btc_cot["contract"], "BTC")
        self.assertIn("percentile_52w", btc_cot)

        crypto_btc = self.client.crypto(pair="BTC-USD")
        self.assertEqual(crypto_btc["pair"], "BTC-USD")

        edgar_all = self.client.edgar()
        self.assertGreaterEqual(edgar_all["tickers_fetched"], 24)
        nvda = self.client.edgar(ticker="nvda")
        self.assertEqual(nvda["ticker"], "NVDA")
        self.assertIn("counts_30d", nvda)

        with self.assertRaises(RegimeAPIError):
            self.client.edgar(ticker="NOT_A_REAL_TICKER")

    def test_mcp_initialize_list_and_call_all_tools(self) -> None:
        init_resp = handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, self.client)
        assert init_resp is not None
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "regimeapi")

        list_resp = handle_rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, self.client)
        assert list_resp is not None
        tool_names = [t["name"] for t in list_resp["result"]["tools"]]
        self.assertEqual(
            tool_names,
            [
                "get_market_regime",
                "get_macro_signals",
                "get_cftc_positioning",
                "get_crypto_regime",
                "get_sec_filings",
                "get_crowding_alerts",
                "get_market_brief",
                "get_fed_liquidity",
                "get_regime_history",
                "get_equity_risk_context",
            ],
        )

        calls = [
            ("get_market_regime", {}),
            ("get_macro_signals", {}),
            ("get_cftc_positioning", {"contract": "ES"}),
            ("get_crypto_regime", {"pair": "BTC-USD"}),
            ("get_sec_filings", {"ticker": "NVDA"}),
        ]
        for idx, (tool_name, args) in enumerate(calls, start=10):
            resp = handle_rpc(
                {
                    "jsonrpc": "2.0",
                    "id": idx,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": args},
                },
                self.client,
            )
            assert resp is not None
            self.assertFalse(resp["result"]["isError"], f"{tool_name} failed: {resp}")
            parsed = json.loads(resp["result"]["content"][0]["text"])
            self.assertIsInstance(parsed, dict)

    def test_crowding_alerts_client_and_mcp(self) -> None:
        out = self.client.crowding_alerts()
        out_alerts = out["crowding_alerts"]
        self.assertEqual(out["contracts_scanned"], 10)
        self.assertEqual(out["alert_count"], len(out["crowding_alerts"]))
        for a in out["crowding_alerts"]:
            pct = a["percentile_52w"]
            self.assertTrue(pct >= 80.0 or pct <= 20.0)
            self.assertEqual(a["alert"], "HIGH_52W_PERCENTILE" if pct >= 80.0 else "LOW_52W_PERCENTILE")
        self.assertLessEqual(len(out["top_edgar_catalysts"]), 5)
        self.assertIn("composite_regime_label", out["composite_regime"])

        # Wide thresholds flag every contract; narrow ones flag none.
        self.assertEqual(self.client.crowding_alerts(high_pct=-1, low_pct=-1)["alert_count"], 10)
        self.assertEqual(self.client.crowding_alerts(high_pct=1000, low_pct=-1000)["alert_count"], 0)

        resp = handle_rpc(
            {
                "jsonrpc": "2.0",
                "id": 42,
                "method": "tools/call",
                "params": {"name": "get_crowding_alerts", "arguments": {"top_catalysts": 3}},
            },
            self.client,
        )
        assert resp is not None
        self.assertFalse(resp["result"]["isError"], resp)
        parsed = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(parsed["contracts_scanned"], 10)
        self.assertLessEqual(len(parsed["top_edgar_catalysts"]), 3)


    def test_brief_liquidity_history_client(self) -> None:
        brief = self.client.brief()
        for key in ("as_of", "composite_score", "regime", "macro_summary", "net_liquidity_usd_b",
                    "liquidity_regime", "liquidity_4w_chg_b", "crowded_futures", "crypto_regime",
                    "top_edgar_catalysts", "endpoints", "mcp_install"):
            self.assertIn(key, brief)
        self.assertLessEqual(len(brief["top_edgar_catalysts"]), 3)
        self.assertGreater(brief["net_liquidity_usd_b"], 0)
        compact = json.dumps(brief, separators=(",", ":"))
        self.assertLess(len(compact), 4800, "brief should stay small enough for LLM context (raised for additive equity_regime/components/independent_context fields)")

        liq = self.client.liquidity()
        self.assertEqual(liq["status"], "ok")
        c = liq["components_usd_b"]
        expected = c["fed_assets_walcl"] - c["tga_wtregen"] - c["rrp_on_h41_date"]
        self.assertAlmostEqual(liq["net_liquidity_usd_b"], expected, places=2)
        self.assertGreater(c["fed_assets_walcl"], 1000.0)  # billions, not millions
        self.assertLess(c["tga_wtregen"], c["fed_assets_walcl"])
        self.assertGreaterEqual(liq["liquidity_score"], -100.0)
        self.assertLessEqual(liq["liquidity_score"], 100.0)
        self.assertIn(liq["liquidity_regime"], {"EXPANDING", "NEUTRAL", "CONTRACTING"})
        self.assertIn("usd_b", liq["change_4w"])
        self.assertIn("usd_b", liq["change_13w"])

        hist = self.client.history()
        dates = [r["date"] for r in hist["records"]]
        self.assertEqual(dates, sorted(set(dates)))
        self.assertEqual(hist["count"], len(dates))
        self.assertGreaterEqual(hist["count"], 1)
        self.assertEqual(len(self.client.history(last_n=1)["records"]), 1)

    def test_brief_liquidity_history_mcp_tools(self) -> None:
        listed = handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, self.client)
        names = {t["name"] for t in listed["result"]["tools"]}
        for tool in ("get_market_brief", "get_fed_liquidity", "get_regime_history"):
            self.assertIn(tool, names)
        for tool, args in (("get_market_brief", {}), ("get_fed_liquidity", {}), ("get_regime_history", {"last_n": 1})):
            resp = handle_rpc(
                {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": tool, "arguments": args}},
                self.client,
            )
            assert resp is not None
            self.assertFalse(resp["result"]["isError"], f"{tool} failed: {resp}")
            parsed = json.loads(resp["result"]["content"][0]["text"])
            self.assertIsInstance(parsed, dict)
        resp = handle_rpc(
            {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "get_regime_history", "arguments": {"last_n": 1}}},
            self.client,
        )
        self.assertEqual(len(json.loads(resp["result"]["content"][0]["text"])["records"]), 1)

    def test_v021_crowding_default_80_20_inclusive(self) -> None:
        out = self.client.crowding_alerts()
        self.assertEqual(out["thresholds"], {"high_pct": 80.0, "low_pct": 20.0})
        flagged = {a["contract"]: a for a in out["crowding_alerts"]}
        cftc = self.client.cftc()
        contracts = cftc.get("contracts") or {}
        expected = {}
        for sym, c in contracts.items():
            pct = c.get("percentile_52w")
            if pct is None:
                continue
            pct = float(pct)
            if pct >= 80.0:
                expected[sym] = "HIGH_52W_PERCENTILE"
            elif pct <= 20.0:
                expected[sym] = "LOW_52W_PERCENTILE"
        self.assertEqual({k: v["alert"] for k, v in flagged.items()}, expected)
        # Matches the site's CFTC crowding flags (CROWDED_LONG / CROWDED_SHORT use 80/20).
        site = {sym for sym, c in contracts.items() if c.get("percentile_52w") is not None and (float(c["percentile_52w"]) >= 80.0 or float(c["percentile_52w"]) <= 20.0)}
        self.assertEqual(set(flagged), site)
        # Net-consistent labels: never CROWDED_LONG on a net-short contract, never CROWDED_SHORT on a net-long one.
        for a in self.client.crowding_alerts()["crowding_alerts"]:
            net = a["noncomm_net"] or 0
            self.assertEqual(a["signal"], a["crowding_flag"])
            if a["signal"] == "CROWDED_LONG":
                self.assertGreater(net, 0)
            if a["signal"] == "CROWDED_SHORT":
                self.assertLess(net, 0)
            self.assertEqual(a["net_direction"], "net_long" if net > 0 else "net_short" if net < 0 else "flat")
        self.assertEqual(set(parsed_extreme := self.client.crowding_alerts()["extreme_long"]),
                         {sym for sym, c in contracts.items() if c.get("crowding_flag") == "CROWDED_LONG"})
        # Inclusive boundaries: thresholds set exactly at a contract's percentile must flag it.
        pcts = sorted(float(c["percentile_52w"]) for c in contracts.values() if c.get("percentile_52w") is not None)
        top, bottom = pcts[-1], pcts[0]
        self.assertIn("HIGH_52W_PERCENTILE", [a["alert"] for a in self.client.crowding_alerts(high_pct=top, low_pct=-1)["crowding_alerts"]])
        self.assertIn("LOW_52W_PERCENTILE", [a["alert"] for a in self.client.crowding_alerts(high_pct=1000, low_pct=bottom)["crowding_alerts"]])

    def test_v021_tool_descriptions_and_version(self) -> None:
        listed = handle_rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}, self.client)
        tools = {t["name"]: t for t in listed["result"]["tools"]}
        sec = tools["get_sec_filings"]["description"]
        self.assertIn("100 major US stocks", sec)
        self.assertNotIn("30 major US stocks", sec)
        crowd = tools["get_crowding_alerts"]
        self.assertIn("80th", crowd["description"])
        self.assertIn("20th", crowd["description"])
        self.assertNotIn("85th", crowd["description"])
        self.assertNotIn("15th", crowd["description"])
        props = crowd["inputSchema"]["properties"]
        self.assertIn("default 80", props["high_pct"]["description"])
        self.assertIn("default 20", props["low_pct"]["description"])
        init = handle_rpc({"jsonrpc": "2.0", "id": 4, "method": "initialize"}, self.client)
        self.assertEqual(init["result"]["serverInfo"]["version"], "0.2.4")
        self.assertEqual(regimeapi.__version__, "0.2.4")

    def test_v024_equity_risk_context_and_routing(self) -> None:
        listed = handle_rpc({"jsonrpc": "2.0", "id": 5, "method": "tools/list"}, self.client)
        tools = {t["name"]: t for t in listed["result"]["tools"]}
        self.assertEqual(len(tools), 10)
        for name, t in tools.items():
            d = t["description"]
            self.assertIn("Do NOT call for", d, name)
            self.assertIn("not intraday", d, name)
            self.assertIn("US macro", d, name)
        self.assertIn("2024-01-03", tools["get_regime_history"]["description"])
        resp = handle_rpc({"jsonrpc": "2.0", "id": 6, "method": "tools/call",
                           "params": {"name": "get_equity_risk_context", "arguments": {}}}, self.client)
        self.assertFalse(resp["result"]["isError"], resp)
        ctx = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(ctx["equity_regime"]["crypto_weight"], 0.0)
        self.assertEqual([p["contract"] for p in ctx["equity_treasury_cftc_positioning"]], ["ES", "NQ", "RTY", "ZN"])
        for p in ctx["equity_treasury_cftc_positioning"]:
            net = p["noncomm_net"] or 0
            if p["signal"] == "CROWDED_LONG":
                self.assertGreater(net, 0)
            if p["signal"] == "CROWDED_SHORT":
                self.assertLess(net, 0)
        self.assertTrue(ctx["not_intraday"])
        brief = self.client.brief()
        keys = list(brief)
        self.assertLess(keys.index("equity_regime"), keys.index("composite_score"))
        self.assertIn("independent_context", brief)
        self.assertIn("components", brief)
        for item in brief["crowded_futures"]:
            net = item.get("net") or 0
            if net < 0:
                self.assertNotEqual(item["bias"], "long", item)
            if net > 0:
                self.assertNotEqual(item["bias"], "short", item)


if __name__ == "__main__":
    unittest.main()
