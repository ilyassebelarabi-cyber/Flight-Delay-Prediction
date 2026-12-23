import io
import time
import zipfile
from pathlib import Path

import pandas as pd
import requests


OUT = Path("data")
YEARS = [2022, 2023, 2024]
SOURCE = "JFK"
TARGETS = ["LGA", "ATL", "PHX"]
AIRPORTS = [SOURCE] + TARGETS
HORIZON_H = 2
WX_TOLERANCE_H = 3
HEADERS = {"User-Agent": "Mozilla/5.0 (academic research; flight-delay study)"}

BTS_URL = ("https://transtats.bts.gov/PREZIP/"
           "On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{y}_{m}.zip")
BTS_COLS = [
    "FlightDate", "Month", "DayOfWeek", "Reporting_Airline", "Tail_Number",
    "Flight_Number_Reporting_Airline", "Origin", "Dest", "CRSDepTime", "CRSArrTime",
    "CRSElapsedTime", "Distance", "Cancelled", "Diverted",

    "DepTime", "DepDelay", "TaxiOut", "WheelsOff", "WheelsOn", "TaxiIn", "ArrDelay",
    "CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay",
]
IEM_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
METAR_NUM = ["tmpf", "dwpf", "relh", "drct", "sknt", "gust", "p01i", "alti", "vsby", "skyl1"]
METAR_STR = ["skyc1", "wxcodes"]
FAA_URL = "https://registry.faa.gov/database/ReleasableAircraft.zip"


TAXI_FUEL_KG_PER_MIN: dict[str, float] = {}
CO2_PER_KG_FUEL = 3.16


def get(url, params=None, tries=4, timeout=300):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            if i == tries - 1:
                raise
            print(f"  retry {i + 1} after error: {e}")
            time.sleep(10 * (i + 1))


def download_bts(year, month):
    out = OUT / "bts" / f"{year}_{month:02d}.parquet"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    print(f"BTS {year}-{month:02d}")
    r = get(BTS_URL.format(y=year, m=month))
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(name) as f:
            df = pd.read_csv(f, usecols=lambda c: c in BTS_COLS, low_memory=False)
    missing = set(BTS_COLS) - set(df.columns)
    if missing:
        print(f"  [warn] missing columns: {sorted(missing)}")
    df = df[df["Origin"].isin(AIRPORTS)]
    df.to_parquet(out, index=False)
    return out


def download_metar(station, year):
    out = OUT / "metar" / f"{station}_{year}.parquet"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    print(f"METAR {station} {year}")
    params = {
        "station": station, "data": METAR_NUM + METAR_STR,
        "year1": year - 1, "month1": 12, "day1": 31,
        "year2": year + 1, "month2": 1, "day2": 1,
        "tz": "Etc/UTC", "format": "onlycomma", "latlon": "no", "elev": "no",
        "missing": "empty", "trace": "0.0001", "direct": "no", "report_type": [3, 4],
    }
    df = pd.read_csv(io.StringIO(get(IEM_URL, params).text))
    df["valid"] = pd.to_datetime(df["valid"], utc=True)
    for c in METAR_NUM:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df.to_parquet(out, index=False)
    time.sleep(5)
    return out


def load_faa_registry():
    out = OUT / "faa_aircraft.parquet"
    if out.exists():
        return pd.read_parquet(out)
    print("FAA registry")
    r = get(FAA_URL)
    kw = dict(dtype=str, encoding="utf-8-sig", encoding_errors="replace")
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        master = pd.read_csv(z.open("MASTER.txt"), **kw)
        ref = pd.read_csv(z.open("ACFTREF.txt"), **kw)
    for d in (master, ref):
        d.columns = d.columns.str.strip()
    master = master[["N-NUMBER", "MFR MDL CODE", "YEAR MFR"]].apply(lambda s: s.str.strip())
    ref = ref[["CODE", "MFR", "MODEL", "NO-ENG", "NO-SEATS"]].apply(lambda s: s.str.strip())
    ac = master.merge(ref, left_on="MFR MDL CODE", right_on="CODE", how="left")
    ac = pd.DataFrame({
        "Tail_Number": "N" + ac["N-NUMBER"],
        "ac_mfr": ac["MFR"], "ac_model": ac["MODEL"],
        "ac_year": pd.to_numeric(ac["YEAR MFR"], errors="coerce"),
        "ac_engines": pd.to_numeric(ac["NO-ENG"], errors="coerce"),
        "ac_seats": pd.to_numeric(ac["NO-SEATS"], errors="coerce"),
    }).drop_duplicates("Tail_Number")
    ac.to_parquet(out, index=False)
    return ac


CAUSES = ["CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay"]
KEY = ["FlightDate", "Reporting_Airline", "Flight_Number_Reporting_Airline", "Origin", "CRSDepTime"]


def clean(df, year):
    n0 = len(df)
    df = df.drop_duplicates()
    df = df.drop_duplicates(subset=KEY, keep="first")
    df = df[(df["Cancelled"] == 0) & (df["Diverted"] == 0)].copy()
    df = df.dropna(subset=["CRSDepTime", "DepDelay", "Origin", "Dest", "Distance"])
    df = df[(df["Distance"] > 0) & (df["CRSElapsedTime"].isna() | (df["CRSElapsedTime"] > 0))]
    df = df[df["DepDelay"].between(-90, 1500)].copy()
    bad_taxi = df["TaxiOut"].notna() & ~df["TaxiOut"].between(1, 240)
    df.loc[bad_taxi, "TaxiOut"] = pd.NA
    df["FlightDate"] = pd.to_datetime(df["FlightDate"])
    df["Tail_Number"] = df["Tail_Number"].astype("string").str.strip().replace("", pd.NA)
    for c in CAUSES:
        df[c] = df[c].fillna(0)
    print(f"  {year}: {n0:,} raw rows -> {len(df):,} clean flights")
    return df.reset_index(drop=True)


def sched_dep_utc(df, tz_map):
    hhmm = df["CRSDepTime"].astype(int).clip(upper=2359)
    local = (df["FlightDate"]
             + pd.to_timedelta(hhmm // 100, unit="h")
             + pd.to_timedelta(hhmm % 100, unit="m"))
    utc = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns, UTC]")
    for ap, idx in df.groupby("Origin").groups.items():
        utc.loc[idx] = (local.loc[idx]
                        .dt.tz_localize(tz_map[ap], ambiguous="NaT", nonexistent="shift_forward")
                        .dt.tz_convert("UTC"))
    return utc


def attach_weather(fl, metar):
    fl = fl.copy()
    fl["wx_cutoff"] = (fl["sched_dep_utc"] - pd.Timedelta(hours=HORIZON_H)).astype("datetime64[ns, UTC]")
    fl = fl.dropna(subset=["wx_cutoff"]).sort_values("wx_cutoff")
    wx = metar.rename(columns={c: f"wx_{c}" for c in METAR_NUM + METAR_STR})
    wx["valid"] = pd.to_datetime(wx["valid"], utc=True).astype("datetime64[ns, UTC]")
    wx = wx.sort_values("valid").drop_duplicates(["station", "valid"])
    out = pd.merge_asof(fl, wx, left_on="wx_cutoff", right_on="valid",
                        left_by="Origin", right_by="station", direction="backward",
                        tolerance=pd.Timedelta(hours=WX_TOLERANCE_H))
    return out.sort_values(["FlightDate", "Origin", "CRSDepTime"]).reset_index(drop=True)


def add_label_and_taxi(df):
    df["y_dep15"] = (df["DepDelay"] >= 15).astype(int)
    ym = df["FlightDate"].dt.to_period("M")

    p10_out = df.groupby([df["Origin"], ym])["TaxiOut"].transform(lambda s: s.quantile(0.10))
    p10_in = df.groupby([df["Dest"], ym])["TaxiIn"].transform(lambda s: s.quantile(0.10))
    df["excess_taxi_out_min"] = (df["TaxiOut"] - p10_out).clip(lower=0)
    df["excess_taxi_in_min"] = (df["TaxiIn"] - p10_in).clip(lower=0)
    return df


def add_schedule_features(df):
    hhmm = df["CRSDepTime"].astype(int).clip(upper=2359)
    df["dep_hour"] = hhmm // 100

    df["sched_deps_same_hour"] = df.groupby(["Origin", "FlightDate", "dep_hour"])["Origin"].transform("size")
    df["ac_age"] = df["FlightDate"].dt.year - df["ac_year"]
    return df


def qc(df, year):
    print(f"\n== {year}: {len(df):,} flights")
    print(df.groupby("Origin").agg(flights=("y_dep15", "size"),
                                   delay_rate=("y_dep15", "mean"),
                                   wx_matched=("wx_tmpf", lambda s: s.notna().mean()),
                                   ac_matched=("ac_model", lambda s: s.notna().mean()))
            .round(3).to_string())


def main():
    import airportsdata
    apdb = airportsdata.load("IATA")
    tz_map = {a: apdb[a]["tz"] for a in AIRPORTS}

    for y in YEARS:
        for m in range(1, 13):
            try:
                download_bts(y, m)
            except Exception as e:
                print(f"  [skip] BTS {y}-{m:02d}: {e}")
        for st in AIRPORTS:
            download_metar(st, y)

    ac = load_faa_registry()
    metar = pd.concat([pd.read_parquet(p) for p in (OUT / "metar").glob("*.parquet")],
                      ignore_index=True)

    for y in YEARS:
        files = sorted((OUT / "bts").glob(f"{y}_*.parquet"))
        if not files:
            continue

        fl = pd.concat([pd.read_parquet(p) for p in files], ignore_index=True)
        fl = clean(fl, y)
        fl = add_label_and_taxi(fl)
        fl["sched_dep_utc"] = sched_dep_utc(fl, tz_map)
        fl = fl.merge(ac, on="Tail_Number", how="left")
        fl = add_schedule_features(fl)
        fl = attach_weather(fl, metar)
        qc(fl, y)
        fl.to_parquet(OUT / f"flights_{y}.parquet", index=False)


if __name__ == "__main__":
    main()
