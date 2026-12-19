#!/usr/bin/env python3
"""Strictly lagged 20-year (2006-2026) benchmark of RegimeAPI's macro regime score vs simple baselines on SPY.

Run from the repository root (or anywhere):
    pip install pandas numpy requests
    python benchmarks/macro_20yr/benchmark_20yr.py

Missing input files are downloaded from public FRED CSVs and Yahoo Finance into ./data/ next to this
script (git-ignored; raw third-party data is never committed). The script writes only
benchmark_20yr_report.json (derived summary metrics) next to itself. Pass --write-daily-series to also
write a local daily audit CSV (contains third-party levels; do not commit it).

The replication check compares the recomputed exact macro score with the public production history at
https://regimeapi.com/v1/history.json (downloaded into ./data/ if missing; skipped if unavailable).

Limitations: the 2006-2026 run is a PROXY that substitutes Moody's Baa - 10Y spread (BAA10Y) for
ICE BofA HY OAS (BAMLH0A0HYM2), which FRED serves only from 2023-12-19. See README.md.

PRODUCTION MACRO FORMULA (collectors/macro.py, history_engine.build_fred_weekly_backfill):
    hy_z   = round(z(HY_OAS vs trailing 252 observations, sample std n-1), 2)
    credit = round(clamp(-20*hy_z, -40, 40), 1)
    vix    = round(clamp((18 - VIX)*2.5, -30, 30), 1)
    curve  = round(clamp(T10Y2Y*25, -20, 20), 1)
    mom    = round(clamp(-(HY_t - HY_{t-20 obs})*100*0.25, -10, 10), 1)
    score  = round(clamp(credit+vix+curve+mom, -100, 100), 1);  >=20 RISK_ON, <=-20 DEFENSIVE, else NEUTRAL
Documented sizing (distribution/repo/regimeapi/examples/alpaca_regime_filter.py): RISK_ON 1.0, NEUTRAL 0.5, DEFENSIVE 0.25.

DATA LIMIT: FRED serves BAMLH0A0HYM2 only from 2023-12-19 (rolling ~3y window), so the EXACT production score
exists only from 2024. The 2006-2026 run uses a PROXY that substitutes Moody's Baa - 10Y (BAA10Y) for HY OAS,
everything else identical. The proxy is NOT the production score. Both are reported.
"""
from __future__ import annotations
import io, json, sys, time, urllib.request, datetime as dt
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
DATA.mkdir(parents=True, exist_ok=True)
START, END = "2006-01-03", "2026-12-18"
COST = 0.0010  # 10 bps one-way per unit of exposure change
TD = 252

# ------------------------------------------------------------------ data
def _dl(url):
    return urllib.request.urlopen(url, timeout=60).read().decode()

def fred(sid):
    p = DATA / f"{sid}.csv"
    if not p.exists():
        for u in (f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", f"https://alfred.stlouisfed.org/graph/alfredgraph.csv?id={sid}"):
            try:
                t = _dl(u)
                if not t.lstrip().startswith("<"):
                    p.write_text(t); break
            except Exception:
                time.sleep(1)
    d = pd.read_csv(p); d.columns = ["date", "v"]
    d["v"] = pd.to_numeric(d["v"], errors="coerce")
    d["date"] = pd.to_datetime(d["date"])
    return d.dropna().set_index("date")["v"].sort_index()

def yahoo_spy():
    p = DATA / "SPY_yahoo.csv"
    if not p.exists():
        import requests
        u = "https://query1.finance.yahoo.com/v8/finance/chart/SPY?period1=1104537600&period2=1797700000&interval=1d&events=div%2Csplit"
        j = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).json()["chart"]["result"][0]
        ts = pd.to_datetime(j["timestamp"], unit="s", utc=True).tz_convert("America/New_York").date
        q = j["indicators"]["quote"][0]
        adj = j["indicators"].get("adjclose", [{}])[0].get("adjclose")
        pd.DataFrame({"date": ts, "close": q["close"], "adjclose": adj or q["close"]}).dropna().to_csv(p, index=False)
    d = pd.read_csv(p, parse_dates=["date"]).set_index("date")
    return d

spy_df = yahoo_spy()
spy = spy_df["adjclose"]                      # dividend + split adjusted = total return
cal = spy.index                               # NYSE trading calendar
spy_close_raw = spy_df["close"]

FRED = {s: fred(s) for s in ["BAMLH0A0HYM2", "BAA10Y", "VIXCLS", "T10Y2Y", "DTB3", "WALCL", "WTREGEN", "RRPONTSYD"]}

def coverage():
    out = {}
    for s, x in FRED.items():
        w = x[(x.index >= "2005-01-01")]
        # business days in range missing (not on calendar of series)
        out[s] = {"first": str(x.index[0].date()), "last": str(x.index[-1].date()), "n_total": int(len(x))}
    out["SPY_adjclose_yahoo"] = {"first": str(spy.index[0].date()), "last": str(spy.index[-1].date()), "n_total": int(len(spy))}
    return out

def asof_on_calendar(series: pd.Series, dates: pd.DatetimeIndex) -> pd.Series:
    """Last observation dated <= each date (forward-fill only; never backfill)."""
    s = series.sort_index()
    idx = np.searchsorted(s.index.values, dates.values, side="right") - 1
    vals = np.where(idx >= 0, s.values[np.clip(idx, 0, None)], np.nan)
    return pd.Series(vals, index=dates)

# ------------------------------------------------------------------ macro score (exact replication)
def credit_features(credit: pd.Series):
    """On the credit series' own observation index: 252-obs z-score (rounded 2) and 20-obs change in bps (rounded 1)."""
    v = credit.values
    z = np.full(len(v), np.nan); ch = np.full(len(v), np.nan)
    for i in range(len(v)):
        win = v[max(0, i - 251): i + 1]
        if len(win) >= 20:
            sd = win.std(ddof=1)
            z[i] = round(0.0 if sd == 0 else (v[i] - win.mean()) / sd, 2)
        else:
            z[i] = 0.0
        ch[i] = round((v[i] - v[i - 20]) * 100.0, 1) if i >= 20 else 0.0
    return pd.Series(z, credit.index), pd.Series(ch, credit.index)

def clamp(x, lo, hi):
    return np.minimum(np.maximum(x, lo), hi)

def macro_score_on_calendar(credit: pd.Series, dates: pd.DatetimeIndex) -> pd.DataFrame:
    z, ch = credit_features(credit)
    # as-of join: last credit observation dated <= date (same as production as-of index)
    zz = asof_on_calendar(z, dates); cc = asof_on_calendar(ch, dates)
    vix = asof_on_calendar(FRED["VIXCLS"], dates)
    yc = asof_on_calendar(FRED["T10Y2Y"], dates)
    credit_c = np.round(clamp(-20.0 * zz, -40, 40), 1)
    vix_c = np.round(clamp((18.0 - vix) * 2.5, -30, 30), 1)
    curve_c = np.round(clamp(yc * 25.0, -20, 20), 1)
    mom_c = np.round(clamp(-cc * 0.25, -10, 10), 1)
    score = np.round(clamp(credit_c + vix_c + curve_c + mom_c, -100, 100), 1)
    lab = pd.Series(np.where(score >= 20, "RISK_ON", np.where(score <= -20, "DEFENSIVE", "NEUTRAL")), index=dates)
    lab[score.isna()] = None
    return pd.DataFrame({"score": score, "label": lab, "credit": credit_c, "vix": vix_c, "curve": curve_c, "mom": mom_c})

def replication_check():
    """Recompute production weekly (Wednesday) macro scores from fresh FRED and compare with production history.json."""
    hp = DATA / "regimeapi_history.json"
    if not hp.exists():
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            hp.write_text(_dl("https://regimeapi.com/v1/history.json"))
        except Exception:
            return {"available": False, "note": "Public production history could not be downloaded; replication check skipped."}
    try:
        h = json.loads(hp.read_text())
    except Exception:
        return {"available": False, "note": "Production history unreadable; replication check skipped."}
    recs = [r for r in h["records"] if r.get("source") == "fred_backfill" and r.get("macro_score") is not None]
    dates = pd.DatetimeIndex([pd.Timestamp(r["date"]) for r in recs])
    m = macro_score_on_calendar(FRED["BAMLH0A0HYM2"], dates)
    diffs = [(r["date"], r["macro_score"], float(m["score"].iloc[i])) for i, r in enumerate(recs) if abs(r["macro_score"] - m["score"].iloc[i]) > 0.051]
    lab_mism = sum(1 for i, r in enumerate(recs) if r.get("regime") != m["label"].iloc[i])
    return {"available": True, "production_weekly_backfill_records": len(recs), "score_mismatches": len(diffs),
            "label_mismatches": lab_mism, "examples": diffs[:5],
            "note": "Recomputed from downloaded FRED CSVs vs public production history https://regimeapi.com/v1/history.json fred_backfill rows."}

# ------------------------------------------------------------------ signals -> target weights (indexed by decision date d)
spy_sma200 = spy_close_raw.rolling(200).mean()   # price vs SMA: use unadjusted close for the SMA comparison (standard); adj used for returns
above200 = (spy_close_raw > spy_sma200).astype(float)
above200[spy_sma200.isna()] = np.nan
vix_cal = asof_on_calendar(FRED["VIXCLS"], cal)
ret_spy_all = spy.pct_change()
rv20 = ret_spy_all.rolling(20).std(ddof=1) * np.sqrt(TD)

proxy = macro_score_on_calendar(FRED["BAA10Y"], cal)
exact = macro_score_on_calendar(FRED["BAMLH0A0HYM2"], cal)
# exact only valid where HY history exists with a full-ish window; mark dates before HY start as invalid
exact.loc[exact.index < FRED["BAMLH0A0HYM2"].index[0], ["score"]] = np.nan
exact.loc[exact.index < FRED["BAMLH0A0HYM2"].index[0], "label"] = None

def tier(label: pd.Series, m: dict) -> pd.Series:
    return label.map(lambda l: m.get(l, np.nan) if l is not None else np.nan).astype(float)

def build_targets(mac: pd.DataFrame) -> dict[str, pd.Series]:
    L = mac["label"]
    t = {}
    t["Buy & Hold SPY"] = pd.Series(1.0, index=cal)
    t["200d SMA 100/0"] = above200.copy()
    t["200d SMA 100/50"] = above200.where(above200 == 1, 0.5).where(above200.notna())
    vf = pd.Series(np.where(vix_cal < 25, 1.0, np.where(vix_cal <= 35, 0.5, 0.0)), index=cal)
    vf[vix_cal.isna()] = np.nan
    t["VIX filter (100/50/0 @25/35)"] = vf
    vt = (0.12 / rv20).clip(upper=1.0)
    t["Vol-target 12% (20d, cap 100%)"] = vt
    t["RegimeAPI 3-Tier (1/0.5/0.25) [documented]"] = tier(L, {"RISK_ON": 1.0, "NEUTRAL": 0.5, "DEFENSIVE": 0.25})
    t["RegimeAPI 3-Tier (1/0.6/0.25)"] = tier(L, {"RISK_ON": 1.0, "NEUTRAL": 0.6, "DEFENSIVE": 0.25})
    t["RegimeAPI 3-Tier (1/0.75/0.25)"] = tier(L, {"RISK_ON": 1.0, "NEUTRAL": 0.75, "DEFENSIVE": 0.25})
    t["RegimeAPI 3-Tier (1/0.5/0)"] = tier(L, {"RISK_ON": 1.0, "NEUTRAL": 0.5, "DEFENSIVE": 0.0})
    t["RegimeAPI Defensive-Cut (1/1/0.25)"] = tier(L, {"RISK_ON": 1.0, "NEUTRAL": 1.0, "DEFENSIVE": 0.25})
    t["RegimeAPI Defensive-Cut (1/1/0)"] = tier(L, {"RISK_ON": 1.0, "NEUTRAL": 1.0, "DEFENSIVE": 0.0})
    dfc = tier(L, {"RISK_ON": 1.0, "NEUTRAL": 1.0, "DEFENSIVE": 0.0})
    hyb = pd.Series(np.where((dfc == 0) | (above200 == 0), 0.25, 1.0), index=cal)
    hyb[dfc.isna() | above200.isna()] = np.nan
    t["Hybrid: 25% if DEFENSIVE or SPY<200d, else 100%"] = hyb
    t["Hybrid: 50% RegimeAPI 3-Tier + 50% 200d SMA 100/0"] = 0.5 * t["RegimeAPI 3-Tier (1/0.5/0.25) [documented]"] + 0.5 * t["200d SMA 100/0"]
    ov = vt * tier(L, {"RISK_ON": 1.0, "NEUTRAL": 1.0, "DEFENSIVE": 0.25})
    t["Vol-target x RegimeAPI Defensive-Cut (x0.25 in DEFENSIVE)"] = ov
    return t

MACRO_DEP = lambda name: name.startswith("RegimeAPI") or name.startswith("Hybrid") or name.startswith("Vol-target x")

# ------------------------------------------------------------------ backtest engine
# Timing: weight held over the close-to-close return of day t (t-1 -> t) is decided at the close of t-1.
#   price-based signals (SMA, realized vol) and the VIX filter: inputs dated <= t-1  (1-trading-day lag)
#   FRED macro inputs: inputs dated <= t-2  (2-trading-day lag; conservative for T+1 publication)
def lag_for(name):
    return 2 if MACRO_DEP(name) else 1

def held_weights(target: pd.Series, lag: int, freq: str) -> pd.Series:
    """Return weight held during each day t."""
    tgt_for_t = target.shift(lag)  # target computed at decision date t-lag... see below
    # target.shift(lag)[t] = target at index t-lag. Decision at close of t-1 uses info through t-1 (lag=1) or t-2 (lag=2).
    if freq == "daily":
        return tgt_for_t
    # weekly: rebalance at the close of the last trading day of each week; new weight applies from next day
    wk = pd.Series(cal.to_period("W-FRI"), index=cal)
    is_week_end_decision = wk != wk.shift(-1)  # decision dates
    # weight decided at close d is target.shift(lag-1)[d] (info through d for lag1, through d-1 for lag2)
    decided = target.shift(lag - 1)
    dec = decided.where(is_week_end_decision)
    held_after_decision = dec.ffill()          # value set at close d, held on days > d
    return held_after_decision.shift(1)

def simulate(w: pd.Series, cash: str):
    df = pd.DataFrame({"w": w, "r": ret_spy_all}).loc[START:END]
    df = df.dropna()
    rf = asof_on_calendar(FRED["DTB3"], df.index).shift(1) / 100.0 / TD   # T-bill rate known before day t; /252 simple
    rf = rf.fillna(0.0)
    cash_r = rf if cash == "tbill" else 0.0
    dw = df["w"].diff().abs()
    dw.iloc[0] = abs(df["w"].iloc[0]) if df["w"].iloc[0] != 1.0 or True else 0.0
    # initial entry cost from cash: B&H pays 10bp once, everyone pays entry
    strat = df["w"] * df["r"] + (1 - df["w"]) * cash_r - dw * COST
    return pd.DataFrame({"ret": strat, "w": df["w"], "dw": dw, "rf": rf, "spy": df["r"]})

def metrics(s: pd.DataFrame) -> dict:
    r = s["ret"]; n = len(r); yrs = n / TD
    eq = (1 + r).cumprod()
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    vol = r.std(ddof=1) * np.sqrt(TD)
    ex = r - s["rf"]
    sharpe = ex.mean() / ex.std(ddof=1) * np.sqrt(TD)
    dd_dev = np.sqrt((np.minimum(ex, 0) ** 2).mean()) * np.sqrt(TD)
    sortino = ex.mean() * TD / dd_dev if dd_dev > 0 else np.nan
    eq0 = pd.concat([pd.Series([1.0]), eq.reset_index(drop=True)])
    mdd = (eq0 / eq0.cummax() - 1).min()
    roll63 = eq / eq.shift(63) - 1
    return {
        "start": str(s.index[0].date()), "end": str(s.index[-1].date()), "days": int(n),
        "CAGR_pct": round(cagr * 100, 2), "AnnVol_pct": round(vol * 100, 2),
        "Sharpe_xs_DTB3": round(sharpe, 3), "Sortino_xs_DTB3": round(sortino, 3),
        "MaxDD_pct": round(mdd * 100, 2), "Calmar": round(cagr / abs(mdd), 3) if mdd < 0 else None,
        "Worst_3M_63d_pct": round(roll63.min() * 100, 2),
        "AnnTurnover_x": round(s["dw"].sum() / yrs, 2),
        "AvgExposure_pct": round(s["w"].mean() * 100, 1),
        "TotalReturn_pct": round((eq.iloc[-1] - 1) * 100, 1),
    }

def window_stats(s: pd.DataFrame, a: str, b: str) -> dict:
    x = s.loc[a:b]
    eq = (1 + x["ret"]).cumprod()
    eq0 = pd.concat([pd.Series([1.0]), eq.reset_index(drop=True)])
    return {"cum_return_pct": round((eq.iloc[-1] - 1) * 100, 2), "max_dd_pct": round((eq0 / eq0.cummax() - 1).min() * 100, 2),
            "avg_exposure_pct": round(x["w"].mean() * 100, 1), "days": int(len(x))}

CRISES = {
    "GFC 2007-10-09..2009-03-09": ("2007-10-09", "2009-03-09"),
    "2011 downgrade 2011-04-29..2011-10-03": ("2011-04-29", "2011-10-03"),
    "2018 Q4 2018-09-20..2018-12-24": ("2018-09-20", "2018-12-24"),
    "COVID crash 2020-02-19..2020-03-23": ("2020-02-19", "2020-03-23"),
    "Full year 2020": ("2020-01-01", "2020-12-31"),
    "2022 bear 2022-01-03..2022-10-12": ("2022-01-03", "2022-10-12"),
    "2023-2026 bull 2023-01-01..2026-12-18": ("2023-01-01", "2026-12-18"),
}

def regime_buckets(mac: pd.DataFrame, lag: int, a: str, b: str) -> dict:
    """Descriptive: regime known for day t (label as of t-lag, same lag as trading) vs SPY returns from close t-1 onward."""
    lab = mac["label"].shift(lag)
    r = ret_spy_all
    fwd21 = spy.shift(-21) / spy - 1   # from close t to close t+21 ... use from close t-1: shift
    f1 = spy.shift(-20) / spy  # placeholder
    # forward return over next h days starting at close t-1: P_{t-1+h}/P_{t-1} - 1
    fwd1m = (spy.shift(-20) / spy - 1).shift(1)
    fwd3m = (spy.shift(-62) / spy - 1).shift(1)
    df = pd.DataFrame({"lab": lab, "r": r, "f1m": fwd1m, "f3m": fwd3m}).loc[a:b]
    out = {}
    for L in ["RISK_ON", "NEUTRAL", "DEFENSIVE", "ALL"]:
        x = df if L == "ALL" else df[df["lab"] == L]
        x_r = x["r"].dropna()
        out[L] = {
            "days": int(len(x_r)), "pct_of_days": round(len(x_r) / df["r"].notna().sum() * 100, 1),
            "mean_ann_return_pct": round(x_r.mean() * TD * 100, 2),
            "geom_ann_return_pct": round(((1 + x_r).prod() ** (TD / len(x_r)) - 1) * 100, 2) if len(x_r) else None,
            "ann_vol_pct": round(x_r.std(ddof=1) * np.sqrt(TD) * 100, 2),
            "worst_day_pct": round(x_r.min() * 100, 2),
            "pct_days_negative": round((x_r < 0).mean() * 100, 1),
            "fwd_1m_mean_pct": round(x["f1m"].mean() * 100, 2), "fwd_1m_worst_pct": round(x["f1m"].min() * 100, 2),
            "fwd_1m_p5_pct": round(x["f1m"].quantile(0.05) * 100, 2),
            "fwd_3m_mean_pct": round(x["f3m"].mean() * 100, 2), "fwd_3m_worst_pct": round(x["f3m"].min() * 100, 2),
            "fwd_3m_p5_pct": round(x["f3m"].quantile(0.05) * 100, 2),
            "fwd_3m_pct_below_-10pct": round((x["f3m"].dropna() < -0.10).mean() * 100, 1),
        }
    return out

def run_block(mac: pd.DataFrame, a: str, b: str, tag: str):
    global START, END
    START, END = a, b
    targets = build_targets(mac)
    res = {"weekly": {"cash0": {}, "tbill": {}}, "daily": {"cash0": {}, "tbill": {}}}
    sims = {}
    for freq in ("weekly", "daily"):
        for name, tg in targets.items():
            w = held_weights(tg, lag_for(name), freq)
            for cash in ("cash0", "tbill"):
                s = simulate(w, cash)
                sims[(freq, name, cash)] = s
                res[freq][cash][name] = metrics(s)
    crisis = {}
    for freq in ("weekly", "daily"):
        for cash in ("cash0", "tbill"):
            crisis[f"{freq}_{cash}"] = {cn: {name: window_stats(sims[(freq, name, cash)], *ab) for name in targets} for cn, ab in CRISES.items()
                                        if pd.Timestamp(ab[0]) >= pd.Timestamp(a) - pd.Timedelta(days=5)}
    return res, crisis, sims, targets

def regime_stats_counts(mac, lag, a, b):
    lab = mac["label"].shift(lag).loc[a:b]
    return {k: int(v) for k, v in lab.value_counts().items()}

# ------------------------------------------------------------------ main
if __name__ == "__main__":
    report = {"generated_local": dt.datetime.now().isoformat(timespec="seconds") + " MT",
              "data_coverage": coverage(), "replication_check": replication_check()}
    # overlap proxy vs exact (daily labels, 2024-01-03..2026-12-18)
    ov = pd.DataFrame({"p": proxy["label"], "e": exact["label"], "ps": proxy["score"], "es": exact["score"]}).loc["2024-01-03":END].dropna()
    report["proxy_vs_exact_overlap_daily"] = {"days": int(len(ov)), "label_agreement_pct": round((ov.p == ov.e).mean() * 100, 1),
                                             "score_correlation": round(ov.ps.corr(ov.es), 3),
                                             "exact_label_share_pct": {k: round(v * 100, 1) for k, v in ov.e.value_counts(normalize=True).items()},
                                             "proxy_label_share_pct": {k: round(v * 100, 1) for k, v in ov.p.value_counts(normalize=True).items()}}
    blocks = {}
    # A) 20-year proxy
    resA, crA, simsA, tgA = run_block(proxy, "2006-01-03", "2026-12-18", "proxy20")
    blocks["A_proxy_BAA10Y_2006_2026"] = {"results": resA, "crises": crA,
        "buckets_daily_lag2": regime_buckets(proxy, 2, "2006-01-03", "2026-12-18"),
        "buckets_by_subperiod": {sp: regime_buckets(proxy, 2, *ab) for sp, ab in {
            "2006-2012": ("2006-01-03", "2012-12-31"), "2013-2019": ("2013-01-01", "2019-12-31"), "2020-2022": ("2020-01-01", "2022-12-31"),
            "2023-2026": ("2023-01-01", "2026-12-18")}.items()}}
    # B) exact production score, 2024-01-03.. (HY OAS available from 2023-12-19; 20-obs minimum reached within days)
    resB, crB, simsB, tgB = run_block(exact, "2024-01-03", "2026-12-18", "exact")
    blocks["B_exact_HY_OAS_2024_2026"] = {"results": resB, "crises": crB, "buckets_daily_lag2": regime_buckets(exact, 2, "2024-01-03", "2026-12-18")}
    # C) proxy on same 2024-2026 window (how the proxy behaves where exact exists)
    resC, crC, simsC, tgC = run_block(proxy, "2024-01-03", "2026-12-18", "proxy_overlap")
    blocks["C_proxy_BAA10Y_2024_2026"] = {"results": resC, "buckets_daily_lag2": regime_buckets(proxy, 2, "2024-01-03", "2026-12-18")}
    report["blocks"] = blocks
    # daily series for audit
    ser = pd.DataFrame({"spy_adj": spy, "proxy_score": proxy["score"], "proxy_label": proxy["label"],
                        "exact_score": exact["score"], "exact_label": exact["label"], "vix": vix_cal, "above_200d": above200})
    for (freq, name, cash), s in simsA.items():
        if cash == "cash0":
            ser.loc[s.index, f"w|{freq}|{name}"] = s["w"]
    if "--write-daily-series" in sys.argv:
        ser.loc["2005-01-01":].to_csv(HERE / "benchmark_20yr_daily_series.csv")
    (HERE / "benchmark_20yr_report.json").write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps(report["replication_check"]), json.dumps(report["proxy_vs_exact_overlap_daily"]))
