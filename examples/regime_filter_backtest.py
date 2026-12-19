"""Inspect RegimeAPI regime history and current triggers.

    pip install regimeapi
    python examples/regime_filter_backtest.py

Pulls /v1/history and /v1/triggers and prints:
  * every regime transition (RISK_ON / NEUTRAL / DEFENSIVE) in the archive,
  * how much time the archive spent in each regime,
  * the current deterministic triggers (regime flips, 2Y percentile extremes,
    CFTC crowding, SEC EDGAR filing bursts).

Honest caveats:
  * Most /v1/history rows are a weekly FRED backfill. Their `regime` label is
    derived from `macro_score`; only daily live snapshots carry
    `composite_score` (0.45 macro + 0.30 crypto + 0.25 CFTC).
  * Backfilled FRED values are latest-revised, not point-in-time vintages.
  * This is a descriptive inspection, not a performance backtest, so no strategy
    returns are computed here. For reproducible strategy returns (20-year SPY
    benchmark vs Buy & Hold, 200-day SMA, VIX and vol-target baselines), see
    benchmarks/macro_20yr/.

Research signals from public data only; not investment advice.
"""

from __future__ import annotations

import json
import urllib.request
from collections import Counter

BASE_URL = "https://regimeapi.com"

try:
    from regimeapi import RegimeAPIClient
except ImportError:  # fall back to the standard library
    RegimeAPIClient = None  # type: ignore[assignment]


def _get(path: str) -> dict:
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        headers={"User-Agent": "regimeapi-examples/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def load() -> tuple[dict, dict]:
    if RegimeAPIClient is not None:
        client = RegimeAPIClient()
        return client.history(), _get("/v1/triggers")
    return _get("/v1/history"), _get("/v1/triggers")


def transitions(records: list[dict]) -> list[tuple[str, str, str, str]]:
    out = []
    prev = None
    for rec in records:
        regime = rec.get("regime")
        if prev is not None and regime != prev:
            out.append((rec.get("date", ""), prev, regime, rec.get("source", "")))
        prev = regime
    return out


def main() -> None:
    history, triggers = load()
    records = history.get("records") or []
    print(f"History: {len(records)} records, {history.get('first_date')} to {history.get('last_date')}")
    print("Sources:", dict(Counter(r.get("source", "unknown") for r in records)))

    counts = Counter(r.get("regime") for r in records)
    total = sum(counts.values()) or 1
    print("\nTime in each regime (all records):")
    for regime in ("RISK_ON", "NEUTRAL", "DEFENSIVE"):
        n = counts.get(regime, 0)
        print(f"  {regime:<10} {n:>4}  {100.0 * n / total:5.1f}%")

    dist = history.get("regime_distribution_2y") or {}
    if dist:
        print(
            f"\n2Y window {dist.get('first_date')} to {dist.get('last_date')} "
            f"({dist.get('observations')} observations): {dist.get('pct_of_time')}"
        )

    flips = transitions(records)
    print(f"\nRegime transitions: {len(flips)}")
    for date, before, after, source in flips:
        print(f"  {date}  {before:<9} -> {after:<9} ({source})")

    pct = history.get("percentiles_2y") or {}
    print(f"\n2Y percentiles (window {pct.get('window_weeks')} weeks):")
    for key in ("composite_score", "macro_score", "hy_oas_bps", "yield_curve_10y_2y_bps", "vix", "net_liquidity_usd_b"):
        item = pct.get(key) or {}
        print(f"  {key:<24} current={item.get('current')}  pct_2y={item.get('percentile_2y')}")

    items = triggers.get("triggers") or []
    print(f"\nActive triggers: {triggers.get('active_count')}  by severity: {triggers.get('counts_by_severity')}")
    for t in items:
        print(f"  [{t.get('severity', '').upper():<6}] ({t.get('category')}) {t.get('summary')}")

    crowding = [t for t in items if t.get("category") == "cftc_crowding"]
    print(f"\nCFTC crowding alerts (>=80th / <=20th 52w percentile): {len(crowding)}")
    for t in crowding:
        print(f"  {t.get('id')}: value={t.get('value')} threshold={t.get('threshold')}")


if __name__ == "__main__":
    main()
