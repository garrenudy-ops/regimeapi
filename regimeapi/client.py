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
