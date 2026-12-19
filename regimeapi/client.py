"""Zero-dependency HTTP client for the Quant Signals public JSON API."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

DEFAULT_BASE_URL = "https://regimeapi.com"


class RegimeAPIError(RuntimeError):
    """Raised when the Quant Signals API returns an HTTP or decoding error."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class RegimeAPIClient:
    """Thin, zero-dependency client for Quant Signals endpoints."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float = 15.0,
        user_agent: str = "regimeapi-python/0.1.0",
    ) -> None:
        resolved = base_url or os.environ.get("REGIMEAPI_BASE_URL") or DEFAULT_BASE_URL
        self.base_url = resolved.rstrip("/")
        self.api_key = api_key or os.environ.get("REGIMEAPI_API_KEY")
        self.timeout = timeout
        self.user_agent = user_agent

    def _get(self, path: str) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = {
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        }
        if self.api_key:
            headers["X-API-Key"] = self.api_key

        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw)
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", errors="replace")[:300]
            raise RegimeAPIError(f"HTTP {err.code} for {url}: {body}", status_code=err.code) from err
        except urllib.error.URLError as err:
            raise RegimeAPIError(f"Network error for {url}: {err.reason}") from err
        except json.JSONDecodeError as err:
            raise RegimeAPIError(f"Invalid JSON from {url}: {err}") from err

    def health(self) -> dict[str, Any]:
        return self._get("/v1/health.json")

    def composite(self) -> dict[str, Any]:
        return self._get("/v1/composite.json")

    def macro(self) -> dict[str, Any]:
        return self._get("/v1/macro.json")

    def cftc(self, contract: str | None = None) -> dict[str, Any]:
        data = self._get("/v1/cftc.json")
        if contract:
            sym = contract.upper().strip()
            contracts = data.get("contracts", {})
            if sym not in contracts:
                raise RegimeAPIError(f"Unknown CFTC contract '{sym}'. Available: {sorted(contracts.keys())}")
            return {
                "generated_at": data.get("generated_at"),
                "contract": sym,
                **contracts[sym],
            }
        return data

    def crypto(self, pair: str | None = None) -> dict[str, Any]:
        data = self._get("/v1/crypto.json")
        if pair:
            sym = pair.upper().strip()
            assets = data.get("assets", {})
            if sym not in assets:
                raise RegimeAPIError(f"Unknown crypto pair '{sym}'. Available: {sorted(assets.keys())}")
            return {
                "generated_at": data.get("generated_at"),
                **assets[sym],
            }
        return data

    def edgar(self, ticker: str | None = None) -> dict[str, Any]:
        data = self._get("/v1/edgar.json")
        if ticker:
            sym = ticker.upper().strip()
            tickers = data.get("tickers", {})
            if sym not in tickers:
                raise RegimeAPIError(f"Ticker '{sym}' not in tracked universe. Available: {sorted(tickers.keys())}")
            return {
                "generated_at": data.get("generated_at"),
                "lookback_days": data.get("lookback_days"),
                "ticker": sym,
                **tickers[sym],
            }
        return data

    def crowding_alerts(
        self,
        high_pct: float = 80.0,
        low_pct: float = 20.0,
        top_catalysts: int = 5,
    ) -> dict[str, Any]:
        """Contracts at COT positioning extremes (>= high_pct or <= low_pct 52w percentile;
        defaults 80/20, matching /v1/cftc and /v1/triggers),
        plus the top SEC EDGAR catalyst tickers and the composite market regime."""
        cftc = self._get("/v1/cftc.json")
        edgar = self._get("/v1/edgar.json")
        composite = self._get("/v1/composite.json")

        alerts: list[dict[str, Any]] = []
        for sym, c in (cftc.get("contracts") or {}).items():
            pct = c.get("percentile_52w")
            if pct is None:
                continue
            try:
                pct = float(pct)
            except (TypeError, ValueError):
                continue
            if pct >= high_pct:
                side = "EXTREME_LONG"
            elif pct <= low_pct:
                side = "EXTREME_SHORT"
            else:
                continue
            alerts.append(
                {
                    "contract": sym,
                    "name": c.get("name"),
                    "asset_class": c.get("asset_class"),
                    "report_date": c.get("report_date"),
                    "percentile_52w": pct,
                    "alert": side,
                    "crowding_flag": c.get("crowding_flag"),
                    "noncomm_net": c.get("noncomm_net"),
                    "wow_net_change": c.get("wow_net_change"),
                }
            )
        alerts.sort(key=lambda a: abs(a["percentile_52w"] - 50.0), reverse=True)

        catalysts = list(edgar.get("top_catalyst_tickers") or [])[: max(0, int(top_catalysts))]

        return {
            "generated_at": cftc.get("generated_at"),
            "cftc_report_date": cftc.get("latest_report_date"),
            "thresholds": {"high_pct": high_pct, "low_pct": low_pct},
            "contracts_scanned": len(cftc.get("contracts") or {}),
            "alert_count": len(alerts),
            "crowding_alerts": alerts,
            "extreme_long": [a["contract"] for a in alerts if a["alert"] == "EXTREME_LONG"],
            "extreme_short": [a["contract"] for a in alerts if a["alert"] == "EXTREME_SHORT"],
            "top_edgar_catalysts": catalysts,
            "composite_regime": {
                "generated_at": composite.get("generated_at"),
                "composite_regime_score": composite.get("composite_regime_score"),
                "composite_regime_label": composite.get("composite_regime_label"),
                "event_risk_level": composite.get("event_risk_level"),
                "status": composite.get("status"),
            },
            "disclaimer": "Public-data research signals only; not investment advice.",
        }

    def brief(self) -> dict[str, Any]:
        """Compact whole-market brief (under ~500 tokens) from /v1/brief."""
        return self._get("/v1/brief.json")

    def liquidity(self) -> dict[str, Any]:
        """Net Fed Liquidity (WALCL - TGA - ON RRP, billions USD) from /v1/liquidity."""
        return self._get("/v1/liquidity.json")

    def history(self, last_n: int | None = None) -> dict[str, Any]:
        """Daily append-only regime archive from /v1/history (optionally only the last N records)."""
        data = self._get("/v1/history.json")
        if last_n is not None:
            n = max(0, int(last_n))
            records = list(data.get("records") or [])
            data = dict(data)
            data["records"] = records[-n:] if n else []
            data["returned"] = len(data["records"])
        return data

    def mcp_discovery(self) -> dict[str, Any]:
        """MCP discovery document from /.well-known/mcp.json."""
        return self._get("/.well-known/mcp.json")
