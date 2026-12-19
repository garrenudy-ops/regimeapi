#!/usr/bin/env python3
"""Reproduce RegimeAPI's 154-week head-to-head baseline benchmark (Jan 2024 - Dec 2026).

Compares the EXACT production weekly FRED macro regime, used as a position-sizing filter,
against Buy & Hold and three one-line baselines (VIX > 20, 10Y-2Y < 0, index < 200-day SMA)
on the S&P 500 (FRED SP500) and NASDAQ Composite (FRED NASDAQCOM).

Standard library only. Research only; not investment advice.

    python3 examples/benchmark_baselines.py                 # download missing FRED CSVs, print tables
    python3 examples/benchmark_baselines.py --data-dir DIR  # use DIR/<SERIES>.csv if present
    python3 examples/benchmark_baselines.py --check         # exit 1 if results differ from the published table
    python3 examples/benchmark_baselines.py --json          # print machine-readable results

Published tables: https://regimeapi.com/methodology/#baseline-benchmark

Production formula replicated (RegimeAPI collectors/macro.py + weekly FRED backfill):
    hy_z   = z-score of HY OAS (BAMLH0A0HYM2) vs its trailing 252 observations (sample std, n-1)
    credit = clamp(-20 * round(hy_z, 2), -40, 40)
    vix    = clamp((18 - VIX) * 2.5, -30, 30)
    curve  = clamp(T10Y2Y * 25, -20, 20)
    mom    = clamp(-(HY_t - HY_{t-20 obs}) * 100 * 0.25, -10, 10)
    score  = clamp(credit + vix + curve + mom, -100, 100);  >= 20 RISK_ON, <= -20 DEFENSIVE

Rules:
    * Weekly grid: every Wednesday from 2024-01-03; weekly close = last index close on or before it.
    * Every input at week t is an as-of join (last observation dated <= t).
    * Strict 1-week lag: the label/signal at t sets the weight held from close(t) to close(t+1).
    * Sizing: RegimeAPI 3-Tier = 1.0 RISK_ON / 0.5 NEUTRAL / 0.25 DEFENSIVE.
              RegimeAPI Defensive-Cut = 0.25 in DEFENSIVE, else 1.0.
              Baselines = 0.25 when triggered, else 1.0 (same cut size as DEFENSIVE).
    * Cash: primary run assumes uninvested cash earns 0%; variant earns DFF as of t (actual/365).
    * Sharpe = mean(weekly return - weekly DFF cash) / stdev * sqrt(52), from the 0%-cash run.
    * Calmar = CAGR / |max drawdown|. No transaction costs are modelled.

Data limit: FRED publishes BAMLH0A0HYM2 only from 2023-12-19, so the exact production score
can only be computed from January 2024. The study covers the weekly macro regime only; historical
CFTC and crypto inputs are not archived, so it does not evaluate the cross-asset composite or the
equity_regime sleeve. FRED values are latest-revised, not point-in-time vintages, and later FRED
revisions can change the numbers slightly.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import datetime as dt
import io
import json
import math
import statistics
import sys
import time
import urllib.request
from pathlib import Path

SERIES = ["VIXCLS", "T10Y2Y", "BAMLH0A0HYM2", "DFF", "SP500", "NASDAQCOM"]
START = "2024-01-03"
REGIMES = ("RISK_ON", "NEUTRAL", "DEFENSIVE")

# Published results (0%-cash run unless noted), used by --check.
PUBLISHED = {
    "SP500": {
        "Buy & Hold": (14.21, 13.53, -14.13, 0.73, 1.01),
        "RegimeAPI 3-Tier (1.0/0.5/0.25)": (8.02, 8.96, -7.94, 0.42, 1.01),
        "RegimeAPI Defensive-Cut (0.25 in DEFENSIVE)": (11.29, 11.52, -10.68, 0.61, 1.06),
        "Baseline: VIX > 20 -> 0.25": (7.47, 10.67, -10.73, 0.32, 0.70),
        "Baseline: 10Y-2Y < 0 -> 0.25": (9.37, 11.78, -14.13, 0.45, 0.66),
        "Baseline: Index < 200d SMA -> 0.25": (12.81, 12.25, -10.19, 0.69, 1.26),
    },
    "NASDAQCOM": {
        "Buy & Hold": (17.37, 19.00, -18.69, 0.71, 0.93),
        "RegimeAPI 3-Tier (1.0/0.5/0.25)": (8.77, 13.00, -11.95, 0.38, 0.73),
        "RegimeAPI Defensive-Cut (0.25 in DEFENSIVE)": (12.54, 16.67, -15.64, 0.53, 0.80),
        "Baseline: VIX > 20 -> 0.25": (6.60, 15.56, -18.52, 0.21, 0.36),
        "Baseline: 10Y-2Y < 0 -> 0.25": (12.10, 16.69, -18.69, 0.51, 0.65),
        "Baseline: Index < 200d SMA -> 0.25": (15.61, 17.40, -13.70, 0.67, 1.14),
    },
}


# ----------------------------------------------------------------------------- data
def _download(series_id: str) -> str:
    last = None
    for url in (f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}",
                f"https://alfred.stlouisfed.org/graph/alfredgraph.csv?id={series_id}"):
        for attempt in range(6):
            try:
                req = url  # urllib default User-Agent; FRED 403s some custom agents
                t = urllib.request.urlopen(req, timeout=40).read().decode()
                if t.lstrip().startswith("<"):
                    raise RuntimeError("block page")
                return t
            except Exception as exc:  # noqa: BLE001
                last = exc
                time.sleep(2.0 * (attempt + 1))  # FRED intermittently returns 403; back off and retry
    raise RuntimeError(
        f"cannot download {series_id}: {last}. Download it in a browser from "
        f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id} and save it as "
        f"<data-dir>/{series_id}.csv, then rerun.")


def load(series_id: str, data_dir: Path, offline: bool) -> list[tuple[str, float]]:
    data_dir.mkdir(parents=True, exist_ok=True)
    p = data_dir / f"{series_id}.csv"
    if not p.exists():
        if offline:
            raise FileNotFoundError(f"missing {p} and --offline given")
        p.write_text(_download(series_id), encoding="utf-8")
    rows = []
    rd = csv.reader(io.StringIO(p.read_text(encoding="utf-8", errors="replace")))
    next(rd, None)
    for row in rd:
        if len(row) < 2 or not row[1].strip() or row[1].strip() == ".":
            continue
        rows.append((row[0].strip(), float(row[1])))
    rows.sort()
    return rows


class S:
    def __init__(self, rows):
        self.d = [d for d, _ in rows]
        self.v = [v for _, v in rows]

    def idx(self, t):  # last index with date <= t
        return bisect.bisect_right(self.d, t) - 1

    def asof(self, t):
        i = self.idx(t)
        return None if i < 0 else self.v[i]


def mean(x):
    return sum(x) / len(x)


def std_dev(x):
    if len(x) < 2:
        return 0.0
    m = mean(x)
    return math.sqrt(sum((a - m) ** 2 for a in x) / (len(x) - 1))


def z_score(cur, win):
    s = std_dev(win)
    return 0.0 if s == 0.0 else (cur - mean(win)) / s


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def label(score):
    return "RISK_ON" if score >= 20.0 else ("DEFENSIVE" if score <= -20.0 else "NEUTRAL")


def macro_score(hy: S, t10: S, vix: S, t: str):
    """Exact production weekly macro score as of date t (None if inputs missing)."""
    hi = hy.idx(t)
    if hi < 0 or t10.asof(t) is None or vix.asof(t) is None:
        return None
    h = hy.v[hi]
    win = hy.v[max(0, hi - 251): hi + 1]
    hy_z = round(z_score(h, win), 2) if len(win) >= 20 else 0.0
    chg = round((h - hy.v[hi - 20]) * 100.0, 1) if hi >= 20 else 0.0
    c = round(clamp(-20.0 * hy_z, -40.0, 40.0), 1)
    v = round(clamp((18.0 - vix.asof(t)) * 2.5, -30.0, 30.0), 1)
    k = round(clamp(t10.asof(t) * 25.0, -20.0, 20.0), 1)
    m = round(clamp(-chg * 0.25, -10.0, 10.0), 1)
    return round(clamp(c + v + k + m, -100.0, 100.0), 1)


def wednesdays(start: str, end: str) -> list[str]:
    d = dt.date.fromisoformat(start)
    d += dt.timedelta(days=(2 - d.weekday()) % 7)
    e = dt.date.fromisoformat(end)
    out = []
    while d <= e:
        out.append(d.isoformat())
        d += dt.timedelta(days=7)
    return out


# ----------------------------------------------------------------------------- metrics
def max_dd(rets):
    w = pk = 1.0
    m = 0.0
    for r in rets:
        w *= 1 + r
        pk = max(pk, w)
        m = min(m, w / pk - 1)
    return m


def perf(rets, weights, cash):
    n = len(rets)
    wealth = 1.0
    for r in rets:
        wealth *= 1 + r
    cagr = wealth ** (52 / n) - 1 if wealth > 0 else -1.0
    vol = statistics.stdev(rets) * math.sqrt(52)
    ex = [r - c for r, c in zip(rets, cash)]
    sd = statistics.stdev(ex)
    sharpe = mean(ex) / sd * math.sqrt(52) if sd > 0 else None
    mdd = max_dd(rets)
    return {
        "cagr_pct": round(cagr * 100, 2),
        "ann_vol_pct": round(vol * 100, 2),
        "max_drawdown_pct": round(mdd * 100, 2),
        "sharpe_excess_dff": round(sharpe, 2) if sharpe is not None else None,
        "calmar": round(cagr / abs(mdd), 2) if mdd < 0 else None,
        "worst_week_pct": round(min(rets) * 100, 2),
        "avg_exposure_pct": round(mean(weights) * 100, 1),
    }


def build_pairs(index: S, weeks, score_fn, vix: S, t10: S, dff: S):
    closes = [index.asof(w) for w in weeks]
    pairs = []
    for i in range(len(weeks) - 1):
        t, t1 = weeks[i], weeks[i + 1]
        sc = score_fn(t)
        if sc is None or closes[i] is None or closes[i + 1] is None:
            continue
        j = index.idx(t)
        sma = mean(index.v[j - 199: j + 1]) if j >= 199 else None
        days = (dt.date.fromisoformat(t1) - dt.date.fromisoformat(t)).days
        cf = dff.asof(t)
        pairs.append({
            "t": t, "t1": t1, "score": sc, "regime": label(sc),
            "fwd": closes[i + 1] / closes[i] - 1,
            "vix_t": vix.asof(t), "t10y2y_t": t10.asof(t),
            "below_sma200": (closes[i] < sma) if sma is not None else None,
            "cash": (cf / 100.0) * days / 365.0 if cf is not None else 0.0,
        })
    return pairs


def bucket_stats(pairs):
    total = len(pairs)
    out = {}
    for lab in REGIMES + ("ALL",):
        ps = pairs if lab == "ALL" else [p for p in pairs if p["regime"] == lab]
        rets = [p["fwd"] for p in ps]
        if len(rets) < 2:
            out[lab] = {"n_weeks": len(rets)}
            continue
        out[lab] = {
            "n_weeks": len(rets),
            "pct_of_sample": round(len(rets) / total * 100, 1),
            "annualized_volatility_pct": round(statistics.stdev(rets) * math.sqrt(52) * 100, 2),
            "mean_weekly_return_pct": round(mean(rets) * 100, 3),
        }
    return out


STRATS = {
    "Buy & Hold": lambda p: 1.0,
    "RegimeAPI 3-Tier (1.0/0.5/0.25)": lambda p: {"RISK_ON": 1.0, "NEUTRAL": 0.5, "DEFENSIVE": 0.25}[p["regime"]],
    "RegimeAPI Defensive-Cut (0.25 in DEFENSIVE)": lambda p: 0.25 if p["regime"] == "DEFENSIVE" else 1.0,
    "Baseline: VIX > 20 -> 0.25": lambda p: 0.25 if p["vix_t"] > 20.0 else 1.0,
    "Baseline: 10Y-2Y < 0 -> 0.25": lambda p: 0.25 if p["t10y2y_t"] < 0.0 else 1.0,
    "Baseline: Index < 200d SMA -> 0.25": lambda p: 0.25 if p["below_sma200"] else 1.0,
}


def strat_table(pairs):
    cash = [p["cash"] for p in pairs]
    res = {}
    for name, fn in STRATS.items():
        w = [fn(p) for p in pairs]
        r0 = [wi * p["fwd"] for wi, p in zip(w, pairs)]
        rc = [wi * p["fwd"] + (1 - wi) * c for wi, p, c in zip(w, pairs, cash)]
        res[name] = {
            "cash_0pct": perf(r0, w, cash),
            "cash_dff": perf(rc, w, cash),
            "exposure_changes": sum(1 for i in range(1, len(w)) if w[i] != w[i - 1]),
        }
    return res


def run(index_name, index, hy, t10, vix, dff):
    weeks = wednesdays(START, index.d[-1])
    pairs = build_pairs(index, weeks, lambda t: macro_score(hy, t10, vix, t), vix, t10, dff)
    return {
        "index": index_name,
        "first_regime_week": pairs[0]["t"],
        "last_regime_week": pairs[-1]["t"],
        "last_forward_week_end": pairs[-1]["t1"],
        "n_pairs": len(pairs),
        "bucket_risk_separation": bucket_stats(pairs),
        "strategies": strat_table(pairs),
    }


def md(ds):
    L = [f"### {ds['index']} - exact production weekly macro regime, {ds['n_pairs']} lagged weekly pairs",
         f"Regime weeks {ds['first_regime_week']} .. {ds['last_regime_week']} -> forward weeks ending {ds['last_forward_week_end']}", "",
         "| Regime at week t | Weeks | Ann. vol next week % | Mean weekly return % |",
         "|---|---|---|---|"]
    for lab, b in ds["bucket_risk_separation"].items():
        L.append(f"| {lab} | {b['n_weeks']} | {b.get('annualized_volatility_pct')} | {b.get('mean_weekly_return_pct')} |")
    L += ["", "| Strategy | CAGR % (0% cash) | CAGR % (DFF cash) | Ann vol % | MaxDD % | Sharpe (xs DFF) | Calmar | Avg exposure % |",
          "|---|---|---|---|---|---|---|---|"]
    for s, r in ds["strategies"].items():
        a, c = r["cash_0pct"], r["cash_dff"]
        L.append(f"| {s} | {a['cagr_pct']} | {c['cagr_pct']} | {a['ann_vol_pct']} | {a['max_drawdown_pct']} | "
                 f"{a['sharpe_excess_dff']} | {a['calmar']} | {a['avg_exposure_pct']} |")
    L.append("")
    return L


def check(results):
    diffs = []
    for idx, pub in PUBLISHED.items():
        st = results[idx]["strategies"]
        if results[idx]["n_pairs"] != 154:
            diffs.append(f"{idx}: n_pairs {results[idx]['n_pairs']} != 154 (FRED data extended? later weeks added)")
        for name, exp in pub.items():
            a = st[name]["cash_0pct"]
            got = (a["cagr_pct"], a["ann_vol_pct"], a["max_drawdown_pct"], a["sharpe_excess_dff"], a["calmar"])
            if any(abs(g - e) > 0.005 for g, e in zip(got, exp)):
                diffs.append(f"{idx} / {name}: got {got}, published {exp}")
    return diffs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default=str(Path(__file__).resolve().parent / "fred_cache"),
                    help="folder holding FRED <SERIES>.csv files (downloaded there if missing)")
    ap.add_argument("--offline", action="store_true", help="never download; fail if a CSV is missing")
    ap.add_argument("--check", action="store_true", help="compare with the published table; exit 1 on mismatch")
    ap.add_argument("--json", action="store_true", help="print JSON instead of markdown tables")
    args = ap.parse_args(argv)

    d = Path(args.data_dir)
    data = {s: S(load(s, d, args.offline)) for s in SERIES}
    hy, t10, vix, dff = data["BAMLH0A0HYM2"], data["T10Y2Y"], data["VIXCLS"], data["DFF"]
    results = {name: run(name, data[name], hy, t10, vix, dff) for name in ("SP500", "NASDAQCOM")}

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        lines = ["# RegimeAPI 154-week head-to-head baseline benchmark (strictly 1-week lagged)", ""]
        for ds in results.values():
            lines += md(ds)
        print("\n".join(lines))

    if args.check:
        diffs = check(results)
        if diffs:
            print("CHECK: differs from published table:", file=sys.stderr)
            for x in diffs:
                print("  " + x, file=sys.stderr)
            return 1
        print("CHECK: matches the published 154-week table exactly.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
