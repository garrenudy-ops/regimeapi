#!/usr/bin/env python3
"""Alpaca + RegimeAPI risk filter (starter example, standard library only).

RegimeAPI is the free macro & market-regime risk-filter layer for AI trading
agents. It pairs with price/broker APIs such as Alpaca: Alpaca supplies prices
and executes orders, RegimeAPI supplies the regime used to size positions.

    python3 examples/alpaca_regime_filter.py                 # dry run, no keys needed
    python3 examples/alpaca_regime_filter.py --symbol QQQ --base-allocation 0.6

What it does:
  1. Fetches https://regimeapi.com/v1/brief (no API key).
  2. Picks the regime label, preferring the 0%-crypto equity_regime sleeve for
     stock/ETF portfolios. Fallback order if data is missing:
       equity_regime -> cross-asset composite (brief "regime") -> /v1/composite
       -> DEFENSIVE (conservative) if RegimeAPI cannot be reached at all.
     If the brief is older than --max-age-hours, sizing is capped at NEUTRAL.
  3. Maps the label to a multiplier: RISK_ON 1.0x, NEUTRAL 0.5x, DEFENSIVE 0.25x
     (--defensive-multiplier 0 for cash). Target allocation = base x multiplier.
  4. Checks a position size against that target.

Modes:
  * Dry run (default): uses --equity (default $100,000) and --price (default
    $100) as a hypothetical account. No Alpaca keys needed.
  * Alpaca paper (read-only check): if ALPACA_API_KEY and ALPACA_SECRET_KEY are
    set, reads the PAPER account equity, positions, and latest price from
    https://paper-api.alpaca.markets and https://data.alpaca.markets.
  * Alpaca paper order: add --submit to place ONE paper market order that moves
    the position toward the target. Never sends orders to the live brokerage.

Environment:
  ALPACA_API_KEY, ALPACA_SECRET_KEY   Alpaca PAPER API keys (optional)
  REGIMEAPI_BASE_URL                  override https://regimeapi.com (optional)

Research signals from public data only; not investment advice.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

REGIME_BASE = os.environ.get("REGIMEAPI_BASE_URL", "https://regimeapi.com").rstrip("/")
PAPER_BASE = "https://paper-api.alpaca.markets"
DATA_BASE = "https://data.alpaca.markets"
USER_AGENT = "regimeapi-alpaca-example/1.0 (+https://github.com/garrenudy-ops/regimeapi)"
VALID_LABELS = ("RISK_ON", "NEUTRAL", "DEFENSIVE")


def _request(url, headers=None, payload=None, timeout=15.0):
    data = json.dumps(payload).encode() if payload is not None else None
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if data is not None:
        hdrs["Content-Type"] = "application/json"
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _parse_ts(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def get_regime(prefer):
    """Return dict(label, score, source, as_of, age_hours, notes) with graceful fallback."""
    notes = []
    brief = composite = None
    try:
        brief = _request(REGIME_BASE + "/v1/brief")
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        notes.append("/v1/brief unavailable (%s); trying /v1/composite" % exc)
    if brief is None:
        try:
            composite = _request(REGIME_BASE + "/v1/composite")
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            notes.append("/v1/composite unavailable (%s)" % exc)

    candidates = []
    doc = brief if brief is not None else composite
    if brief is not None:
        eq = brief.get("equity_regime") or {}
        cross = ("cross-asset composite (/v1/brief regime)", brief.get("regime"), brief.get("composite_score"))
        equity = ("equity_regime (/v1/brief, 0% crypto)", eq.get("regime"), eq.get("score"))
        candidates = [equity, cross] if prefer == "equity" else [cross, equity]
    elif composite is not None:
        eq = composite.get("equity_regime") or {}
        cross = ("cross-asset composite (/v1/composite)", composite.get("composite_regime_label"),
                 composite.get("composite_regime_score"))
        equity = ("equity_regime (/v1/composite, 0% crypto)", eq.get("regime"), eq.get("score"))
        candidates = [equity, cross] if prefer == "equity" else [cross, equity]

    for idx, (source, label, score) in enumerate(candidates):
        if isinstance(label, str) and label.upper() in VALID_LABELS:
            if idx > 0:
                notes.append("preferred regime missing; fell back to " + source)
            as_of = doc.get("as_of") or doc.get("generated_at")
            ts = _parse_ts(as_of)
            age = (datetime.now(timezone.utc) - ts).total_seconds() / 3600 if ts else None
            return {"label": label.upper(), "score": score, "source": source, "as_of": as_of,
                    "age_hours": age, "notes": notes}
        if label is not None:
            notes.append("unrecognized label %r from %s" % (label, source))

    notes.append("no usable regime from RegimeAPI; defaulting to DEFENSIVE (conservative sizing)")
    return {"label": "DEFENSIVE", "score": None, "source": "fallback default", "as_of": None,
            "age_hours": None, "notes": notes}


class AlpacaPaper:
    """Minimal Alpaca PAPER client. Hard-wired to paper-api.alpaca.markets."""

    def __init__(self, key, secret):
        self.headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}

    def account(self):
        return _request(PAPER_BASE + "/v2/account", self.headers)

    def position_qty(self, symbol):
        try:
            pos = _request(PAPER_BASE + "/v2/positions/" + urllib.parse.quote(symbol), self.headers)
            return float(pos.get("qty", 0))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:  # no open position
                return 0.0
            raise

    def latest_price(self, symbol):
        url = DATA_BASE + "/v2/stocks/" + urllib.parse.quote(symbol) + "/trades/latest?feed=iex"
        return float(_request(url, self.headers)["trade"]["p"])

    def submit_market_order(self, symbol, qty, side):
        body = {"symbol": symbol, "qty": str(qty), "side": side, "type": "market", "time_in_force": "day"}
        return _request(PAPER_BASE + "/v2/orders", self.headers, body)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Alpaca + RegimeAPI risk filter (paper trading, dry-run by default).")
    ap.add_argument("--symbol", default="SPY", help="stock/ETF to size (default SPY)")
    ap.add_argument("--base-allocation", type=float, default=1.0,
                    help="fraction of equity at full size, 0-1 (default 1.0)")
    ap.add_argument("--prefer", choices=("equity", "composite"), default="equity",
                    help="equity = 0%%-crypto equity_regime (default, for stocks/ETFs); composite = cross-asset composite")
    ap.add_argument("--defensive-multiplier", type=float, default=0.25,
                    help="multiplier in DEFENSIVE (default 0.25; 0 = cash)")
    ap.add_argument("--max-age-hours", type=float, default=96,
                    help="if the brief is older, cap sizing at NEUTRAL (default 96)")
    ap.add_argument("--equity", type=float, default=100000, help="hypothetical account equity for dry run")
    ap.add_argument("--price", type=float, default=100.0, help="hypothetical price for dry run")
    ap.add_argument("--submit", action="store_true",
                    help="place ONE Alpaca PAPER order toward the target (requires paper keys)")
    ap.add_argument("--json", action="store_true", help="print machine-readable JSON instead of text")
    args = ap.parse_args(argv)

    if not 0 < args.base_allocation <= 1:
        ap.error("--base-allocation must be in (0, 1]")
    if not 0 <= args.defensive_multiplier <= 1:
        ap.error("--defensive-multiplier must be in [0, 1]")
    if args.price <= 0 or args.equity <= 0:
        ap.error("--price and --equity must be positive")
    symbol = args.symbol.upper()

    multipliers = {"RISK_ON": 1.0, "NEUTRAL": 0.5, "DEFENSIVE": args.defensive_multiplier}
    regime = get_regime(args.prefer)
    label = regime["label"]
    if regime["age_hours"] is not None and regime["age_hours"] > args.max_age_hours and multipliers[label] > 0.5:
        regime["notes"].append("brief is %.1fh old (> %gh); capping sizing at NEUTRAL"
                               % (regime["age_hours"], args.max_age_hours))
        label = "NEUTRAL"
    multiplier = multipliers[label]
    target_alloc = args.base_allocation * multiplier

    key, secret = os.environ.get("ALPACA_API_KEY"), os.environ.get("ALPACA_SECRET_KEY")
    use_alpaca = bool(key and secret)
    if args.submit and not use_alpaca:
        print("--submit needs ALPACA_API_KEY and ALPACA_SECRET_KEY (paper keys).", file=sys.stderr)
        return 2

    if use_alpaca:
        alpaca = AlpacaPaper(key, secret)
        try:
            equity = float(alpaca.account()["equity"])
            current_qty = alpaca.position_qty(symbol)
            price = alpaca.latest_price(symbol)
        except (urllib.error.URLError, KeyError, ValueError, OSError) as exc:
            print("Alpaca paper API error: %s" % exc, file=sys.stderr)
            return 1
        mode = "Alpaca PAPER account (read-only check)"
    else:
        alpaca = None
        equity, current_qty, price = args.equity, 0.0, args.price
        mode = ("DRY RUN (hypothetical account; set ALPACA_API_KEY + ALPACA_SECRET_KEY "
                "to check your Alpaca paper account)")

    target_value = equity * target_alloc
    target_qty = math.floor(target_value / price)
    delta = target_qty - current_qty
    current_value = current_qty * price

    order = None
    if args.submit and alpaca is not None:
        whole = int(math.floor(abs(delta)))
        if whole >= 1:
            try:
                order = alpaca.submit_market_order(symbol, whole, "buy" if delta > 0 else "sell")
                mode = "Alpaca PAPER order submitted"
            except urllib.error.HTTPError as exc:
                print("Alpaca paper order rejected: HTTP %s %s" % (exc.code, exc.read().decode(errors="replace")),
                      file=sys.stderr)
                return 1
        else:
            mode = "Alpaca PAPER: already within 1 share of target; no order"

    action = "BUY" if delta >= 1 else ("SELL" if delta <= -1 else "HOLD")
    result = {
        "mode": mode,
        "regime_label_used": label,
        "regime_label_raw": regime["label"],
        "regime_score": regime["score"],
        "regime_source": regime["source"],
        "regime_as_of": regime["as_of"],
        "regime_age_hours": round(regime["age_hours"], 1) if regime["age_hours"] is not None else None,
        "multiplier": multiplier,
        "base_allocation": args.base_allocation,
        "target_allocation": round(target_alloc, 4),
        "symbol": symbol,
        "account_equity": equity,
        "price": price,
        "current_qty": current_qty,
        "current_allocation": round(current_value / equity, 4) if equity else None,
        "target_value": round(target_value, 2),
        "target_qty": target_qty,
        "shares_to_trade": delta,
        "action": action,
        "order": {k: order.get(k) for k in ("id", "status", "side", "qty", "symbol")} if order else None,
        "notes": regime["notes"],
    }

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print("Alpaca + RegimeAPI risk filter")
    print("  Mode:              " + mode)
    print("  Regime source:     " + regime["source"])
    score_txt = " (score %s)" % regime["score"] if regime["score"] is not None else ""
    age_txt = " (%.1fh old)" % regime["age_hours"] if regime["age_hours"] is not None else ""
    print("  Regime label:      %s%s   as_of %s%s" % (regime["label"], score_txt, regime["as_of"], age_txt))
    if label != regime["label"]:
        print("  Label used:        " + label)
    print("  Multiplier:        %.2fx   (RISK_ON 1.0x, NEUTRAL 0.5x, DEFENSIVE %gx)"
          % (multiplier, args.defensive_multiplier))
    print("  Target allocation: %.2f x %.2f = %.2f%% of equity" % (args.base_allocation, multiplier, target_alloc * 100))
    print("  Account equity:    $%s" % format(equity, ",.2f"))
    print("  %s price:%s $%s" % (symbol, " " * max(1, 12 - len(symbol)), format(price, ",.2f")))
    print("  Current position:  %g shares ($%s)" % (current_qty, format(current_value, ",.2f")))
    print("  Target position:   %d shares ($%s)" % (target_qty, format(target_value, ",.2f")))
    print("  Sizing check:      " + action + (" %g shares" % abs(delta) if action != "HOLD" else ""))
    if order:
        print("  Paper order:       %s %s %s -> %s (id %s)" % (order.get("side"), order.get("qty"),
                                                             order.get("symbol"), order.get("status"), order.get("id")))
    for n in regime["notes"]:
        print("  Note: " + n)
    print("  Research signals only; not investment advice.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
