"""
The VARIANCE RISK PREMIUM on NIFTY — is implied vol systematically above realised? (2026-08-25)

WHY THIS, AFTER ~55 FAILED HYPOTHESES
    Everything tested today was equities or crypto SPOT. Options were skipped early because NSE
    blocks option-chain access — but the chain is not needed. India VIX *is* 30-day implied
    volatility, and realised volatility can be computed from Nifty prices directly.

    The variance risk premium (implied > subsequent realised) is among the most robust documented
    premia in finance. Crucially it is a RISK PREMIUM, NOT A FORECAST — the exact category that
    produced both of today's survivors, and the opposite of the ~50 price-forecast hypotheses that
    all died with a positive mean and a negative median.

    Economic mechanism: buyers of options are paying for insurance. Sellers get paid for carrying
    crash risk. That payment does not require predicting direction.

WHAT IS MEASURED
    VRP(t) = India VIX(t)  -  realised volatility of Nifty over the NEXT 30 calendar days
    A positive VRP means option sellers were overpaid for the risk that actually materialised.

DISCIPLINE APPLIED FROM TODAY'S FAILURES
    1. MEDIAN, not just mean — a positive mean with a negative median is a lottery ticket.
    2. ERA SPLIT IN THE SAME OUTPUT as the headline. E1 funding carry showed t=6.00 pooled and
       turned out to be one 2020-21 regime; the gate came too late. Not repeating that.
    3. The TAIL is the whole question for short volatility. Feb-2018 and Mar-2020 destroyed
       short-vol funds. Worst-case periods are reported explicitly, not buried.
    4. No lookahead: VIX at t is known at t; realised vol is measured strictly AFTER t.

WHAT WOULD FALSIFY IT
    - median VRP <= 0 (then it is tail-driven, i.e. selling insurance that occasionally ruins you)
    - VRP concentrated in one era (the E1 failure mode)
    - the worst decile of outcomes wiping out years of accumulation
"""
import sys, os, math, statistics
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

CACHE = None
HORIZON_DAYS = 21          # ~30 calendar days of trading


def fetch_series(start_year=2010):
    """
    India VIX + Nifty 50 daily closes from yfinance.

    BUG FIXED 2026-08-25: the first version used nselib's index_data, which silently returned
    only ~70 rows per year (of ~250), and a reversed-rolling forward-vol trick that produced
    absurd values (Nifty "realised vol" of 153%, which never happened). A strongly NEGATIVE
    variance premium also contradicts decades of global evidence in every major market — when a
    result disagrees with that much literature, suspect the code.
    """
    import yfinance as yf
    df = yf.download(["^NSEI", "^INDIAVIX"], start=f"{start_year}-01-01",
                     progress=False, auto_adjust=True)["Close"]
    df = df.rename(columns={"^NSEI": "nifty", "^INDIAVIX": "vix"}).dropna()
    return df["vix"], df["nifty"]


def build_vrp(vix, nifty, horizon=HORIZON_DAYS):
    """
    VRP = implied vol at t  minus  realised vol measured over (t, t+horizon].

    Realised vol uses the FORWARD window only — strictly after t — so there is no lookahead in
    the signal. Computed by shifting the return series backwards, then taking a trailing std, so
    each row's window is the NEXT `horizon` returns.
    """
    df = pd.DataFrame({"vix": vix, "nifty": nifty}).dropna()
    rets = np.log(df["nifty"]).diff()
    # realised vol over the NEXT `horizon` days, annualised, in vol points
    fwd = rets.shift(-horizon).rolling(horizon).std()
    fwd = rets.rolling(horizon).std().shift(-horizon)
    df["rv_fwd"] = fwd * math.sqrt(252) * 100
    df["vrp"] = df["vix"] - df["rv_fwd"]
    return df.dropna(subset=["vrp"])


def stats(v):
    if len(v) < 30:
        return None
    n = len(v); m = statistics.mean(v); sd = statistics.pstdev(v) or 1e-9
    s = sorted(v)
    return {"n": n, "mean": m, "median": statistics.median(v), "t": m / (sd / math.sqrt(n)),
            "hit": sum(1 for x in v if x > 0) / n * 100,
            "p05": s[int(0.05 * n)], "p01": s[int(0.01 * n)], "worst": s[0]}


def line(label, s):
    if not s:
        return f"  {label:<26} too few"
    return (f"  {label:<26} n={s['n']:>5}  mean {s['mean']:>6.2f}  MED {s['median']:>6.2f}  "
            f"t={s['t']:>6.2f}  positive {s['hit']:>5.1f}%  p05 {s['p05']:>7.2f}  "
            f"worst {s['worst']:>7.2f}")


def main():
    print("fetching India VIX + Nifty (cached after first run)...", flush=True)
    vix, nifty = fetch_series(2010)
    if vix is None or nifty is None:
        print("data unavailable")
        return
    df = build_vrp(vix, nifty)
    print(f"\n{len(df):,} overlapping days  {df.index[0].date()} -> {df.index[-1].date()}")
    print(f"mean VIX {df['vix'].mean():.2f}   mean forward realised vol {df['rv_fwd'].mean():.2f}\n")

    print("=" * 112)
    print("VARIANCE RISK PREMIUM — VIX minus SUBSEQUENT realised vol (in vol points)")
    print("Positive = option sellers were overpaid for the risk that actually materialised.")
    print("=" * 112)
    allv = list(df["vrp"].values)
    print(line("ALL DAYS", stats(allv)))

    print("\n  --- ERA SPLIT (run here, not after celebrating — the E1 lesson) ---")
    for lbl, yrs in (("2010-2014", range(2010, 2015)),
                     ("2015-2018", range(2015, 2019)),
                     ("2019-2021 (covid era)", range(2019, 2022)),
                     ("2022-2026 (recent)", range(2022, 2027))):
        sub = list(df[df.index.year.isin(list(yrs))]["vrp"].values)
        print(line(f"    {lbl}", stats(sub)))

    print("\n  --- BY YEAR ---")
    for y in sorted(df.index.year.unique()):
        sub = list(df[df.index.year == y]["vrp"].values)
        print(line(f"    {y}", stats(sub)))

    print("\n" + "=" * 112)
    print("THE TAIL — the whole question for short volatility")
    print("=" * 112)
    s = stats(allv)
    worst_days = df.nsmallest(8, "vrp")
    print(f"  1st percentile VRP: {s['p01']:.2f} vol points")
    print(f"  worst 8 days (VIX was far BELOW what realised — a short-vol seller's nightmare):")
    for dt, row in worst_days.iterrows():
        print(f"    {dt.date()}  VIX {row['vix']:>6.2f}  realised {row['rv_fwd']:>6.2f}  "
              f"VRP {row['vrp']:>7.2f}")

    print("\n" + "=" * 112)
    print("VERDICT")
    print("=" * 112)
    if not s:
        print("  insufficient data")
        return
    eras = {}
    for lbl, yrs in (("2010-2014", range(2010, 2015)), ("2015-2018", range(2015, 2019)),
                     ("2019-2021", range(2019, 2022)), ("2022-2026", range(2022, 2027))):
        eras[lbl] = stats(list(df[df.index.year.isin(list(yrs))]["vrp"].values))
    stable = all(e and e["median"] > 0 for e in eras.values())
    print(f"  pooled: mean {s['mean']:+.2f} vol pts, MEDIAN {s['median']:+.2f}, t={s['t']:.2f}, "
          f"positive {s['hit']:.0f}% of days")
    print(f"  era medians: " + "  ".join(f"{k} {v['median']:+.2f}" for k, v in eras.items() if v))
    if s["median"] > 0 and stable:
        print("\n  -> VRP IS POSITIVE AND STABLE ACROSS ERAS. This is a genuine, persistent")
        print("     risk premium — unlike E1 carry, it does not live in one regime.")
        print(f"     But note the tail: 1st pct is {s['p01']:.2f} vol points. Short vol is")
        print("     precisely the trade that pays steadily and then ruins you. Sizing is everything.")
    elif s["median"] > 0:
        print("\n  -> Positive overall but NOT stable across eras — the E1 failure mode. Distrust.")
    else:
        print("\n  -> Median VRP is not positive. No harvestable premium here.")


if __name__ == "__main__":
    main()
