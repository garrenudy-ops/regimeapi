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
        self.assertEqual(out["contracts_scanned"], 10)
        self.assertEqual(out["alert_count"], len(out["crowding_alerts"]))
        for a in out["crowding_alerts"]:
            pct = a["percentile_52w"]
            self.assertTrue(pct > 85.0 or pct < 15.0)
            self.assertEqual(a["alert"], "EXTREME_LONG" if pct > 85.0 else "EXTREME_SHORT")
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


if __name__ == "__main__":
    unittest.main()
