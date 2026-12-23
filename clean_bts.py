"""
clean_bts.py — download ONE month of BTS on-time data and clean it.

Colab:
    !pip install -q pandas pyarrow requests tabulate
    !python clean_bts.py --year 2024 --month 1
    # or, if you already downloaded the zip from TranStats by hand:
    !python clean_bts.py --zip On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2024_1.zip

Outputs (folder clean_out/):
    bts_YYYY_MM_clean.csv               completed flights, cleaned, with label
    bts_YYYY_MM_cancelled_diverted.csv  kept apart so they don't bias delays
    cleaning_report.md                  every step with row counts (for the report / AI audit trail)
"""
import argparse
import io
import zipfile
from pathlib import Path

import pandas as pd
import requests

AIRPORTS = ["JFK", "LGA", "EWR", "BOS", "ORD", "ATL", "DFW", "DEN", "PHX", "SEA", "MIA", "SFO"]
URL = ("https://transtats.bts.gov/PREZIP/"
       "On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{y}_{m}.zip")
COLS = [
    "FlightDate", "Month", "DayOfWeek", "Reporting_Airline", "Tail_Number",
    "Flight_Number_Reporting_Airline", "Origin", "Dest", "CRSDepTime", "CRSArrTime",
    "CRSElapsedTime", "Distance", "Cancelled", "Diverted",
    "DepTime", "DepDelay", "DepDel15", "TaxiOut", "TaxiIn", "ArrDelay", "ArrDel15",
    "CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay",
]
FEATURES = ["FlightDate", "Month", "DayOfWeek", "dep_hour", "Reporting_Airline", "Tail_Number",
            "Origin", "Dest", "CRSElapsedTime", "Distance", "sched_deps_same_hour"]
OUTCOMES = ["DepTime", "DepDelay", "TaxiOut", "TaxiIn", "ArrDelay", "CarrierDelay", "WeatherDelay",
            "NASDelay", "SecurityDelay", "LateAircraftDelay"]
CAUSES = ["CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay"]


class Report:
    def __init__(self):
        self.rows = []

    def log(self, step, before, after, note=""):
        self.rows.append((step, before, after, before - after, note))
        print(f"{step:<45} {before:>9,} -> {after:>9,}  {note}")

    def write(self, path, extra):
        lines = ["# BTS cleaning report", "", "| Step | Rows before | Rows after | Removed | Note |",
                 "| --- | ---: | ---: | ---: | --- |"]
        lines += [f"| {s} | {b:,} | {a:,} | {r:,} | {n} |" for s, b, a, r, n in self.rows]
        path.write_text("\n".join(lines + [""] + extra) + "\n")


def load(args):
    if args.zip:
        data = Path(args.zip).read_bytes()
    else:
        r = requests.get(URL.format(y=args.year, m=args.month), timeout=300,
                         headers={"User-Agent": "Mozilla/5.0 (academic research)"})
        r.raise_for_status()
        data = r.content
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(name) as f:
            df = pd.read_csv(f, usecols=lambda c: c in COLS, low_memory=False)
    missing = set(COLS) - set(df.columns)
    if missing:
        print(f"[warn] columns not in file: {sorted(missing)}")
    return df


def clean(df, all_airports=False):
    rep = Report()
    n = len(df)

    # 1. scope: departures from the study airports
    if not all_airports:
        df = df[df["Origin"].isin(AIRPORTS)]
        rep.log("1. Keep departures from 12 study airports", n, len(df)); n = len(df)

    # 2. duplicates
    df = df.drop_duplicates()
    rep.log("2a. Drop exact duplicate rows", n, len(df)); n = len(df)
    key = ["FlightDate", "Reporting_Airline", "Flight_Number_Reporting_Airline", "Origin", "CRSDepTime"]
    df = df.drop_duplicates(subset=key, keep="first")
    rep.log("2b. Drop duplicate flight keys", n, len(df), "same date/airline/flight/origin/time"); n = len(df)

    # 3. cancelled / diverted kept apart
    cd_mask = (df["Cancelled"] == 1) | (df["Diverted"] == 1)
    cancelled_diverted = df[cd_mask].copy()
    df = df[~cd_mask].copy()
    rep.log("3. Move cancelled/diverted to separate file", n, len(df)); n = len(df)

    # 4. rows unusable without schedule or departure delay
    df = df.dropna(subset=["CRSDepTime", "DepDelay", "Origin", "Dest", "Distance"])
    rep.log("4. Drop rows missing schedule/delay/route", n, len(df)); n = len(df)

    # 5. implausible values
    df = df[(df["Distance"] > 0) & (df["CRSElapsedTime"].isna() | (df["CRSElapsedTime"] > 0))]
    rep.log("5a. Drop non-positive distance/duration", n, len(df)); n = len(df)
    df = df[df["DepDelay"].between(-90, 1500)]
    rep.log("5b. Drop DepDelay outside [-90, 1500] min", n, len(df), "data-entry errors"); n = len(df)
    bad_taxi = ~df["TaxiOut"].between(1, 240) & df["TaxiOut"].notna()
    df.loc[bad_taxi, "TaxiOut"] = pd.NA
    rep.log("5c. Set TaxiOut outside [1, 240] to missing", n, len(df), f"{int(bad_taxi.sum()):,} values")

    # 6. types and time features
    df["FlightDate"] = pd.to_datetime(df["FlightDate"])
    hhmm = df["CRSDepTime"].astype(int).clip(upper=2359)   # BTS writes midnight as 2400
    df["dep_hour"] = hhmm // 100
    df["sched_deps_same_hour"] = df.groupby(["Origin", "FlightDate", "dep_hour"])["Origin"].transform("size")
    df["Tail_Number"] = df["Tail_Number"].astype("string").str.strip().replace("", pd.NA)
    no_tail = int(df["Tail_Number"].isna().sum())
    rep.log("6. Fix types, 2400 -> 23:59, derive hour/congestion", n, len(df), f"{no_tail:,} missing tail numbers kept")

    # 7. delay causes: BTS fills them only for arrival delays >= 15 min -> 0 otherwise
    for c in CAUSES:
        df[c] = df[c].fillna(0)
    rep.log("7. Fill delay-cause minutes with 0 when not reported", n, len(df), "outcome columns only")

    # 8. label + consistency check
    df["y_dep15"] = (df["DepDelay"] >= 15).astype(int)
    mismatch = int((df["DepDel15"].notna() & (df["DepDel15"] != df["y_dep15"])).sum())
    rep.log("8. Create label y_dep15 = DepDelay >= 15", n, len(df), f"{mismatch:,} mismatches with BTS DepDel15")

    df = df[FEATURES + ["y_dep15"] + OUTCOMES].sort_values(["FlightDate", "Origin", "dep_hour"])
    return df, cancelled_diverted, rep


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--year", type=int, default=2024)
    p.add_argument("--month", type=int, default=1)
    p.add_argument("--zip", help="path to a BTS zip you downloaded by hand")
    p.add_argument("--all-airports", action="store_true")
    args = p.parse_args()

    out = Path("clean_out"); out.mkdir(exist_ok=True)
    raw = load(args)
    clean_df, cd, rep = clean(raw, args.all_airports)
    tag = f"{args.year}_{args.month:02d}"
    clean_df.to_csv(out / f"bts_{tag}_clean.csv", index=False)
    cd.to_csv(out / f"bts_{tag}_cancelled_diverted.csv", index=False)

    summary = (clean_df.groupby("Origin")
               .agg(flights=("y_dep15", "size"), delay_rate=("y_dep15", "mean"),
                    mean_dep_delay=("DepDelay", "mean"), mean_taxi_out=("TaxiOut", "mean"))
               .round(3).sort_values("flights", ascending=False))
    extra = ["## Result", "",
             f"- Raw rows loaded: {len(raw):,}",
             f"- Clean completed flights: {len(clean_df):,}",
             f"- Cancelled/diverted (separate file): {len(cd):,}",
             f"- Overall delay rate (dep >= 15 min): {clean_df['y_dep15'].mean():.1%}", "",
             "## Per airport", "", summary.to_markdown(), "",
             "## Columns", "",
             f"- Features (known before departure): {', '.join(FEATURES)}",
             "- Label: y_dep15",
             f"- Outcomes (NEVER model inputs; label/fuel analysis only): {', '.join(OUTCOMES)}"]
    rep.write(out / "cleaning_report.md", extra)
    print(f"\nDone -> {out.resolve()}")


if __name__ == "__main__":
    main()
