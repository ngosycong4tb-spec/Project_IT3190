"""
TV1 - Gop cac file thang, kiem tra mui gio va chat luong du lieu.

Dau vao : data/raw/airquality/*.csv, data/raw/hourly/*.csv
Dau ra  :
  data/airquality_hanoi.csv   (moi gio 1 dong, sap xep theo thoi gian UTC)
  data/weather_hanoi.csv
  data/data_summary.txt       (bao cao kiem tra: so ban ghi, khoang thoi gian,
                               mui gio, gio bi thieu, gia tri thieu, thong ke)

Quy uoc thoi gian: cot khoa de ghep bang la `ts` (Unix, UTC) va
`timestamp_utc`. Cot `datetime_local` = gio Ha Noi (UTC+7, khong co gio mua he).

Cach chay:   python src/check_data.py
"""
from datetime import timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data"
TZ_OFFSET = timedelta(hours=7)     # Asia/Ho_Chi_Minh

AQ_COLS = ["aqi", "pm25", "pm10", "o3", "no2", "so2", "co"]
W_COLS = ["temp", "app_temp", "rh", "dewpt", "pres", "slp", "wind_spd",
          "wind_gust_spd", "wind_dir", "precip", "clouds", "vis", "uv",
          "solar_rad", "ghi", "dni", "dhi", "snow"]


def load(endpoint):
    files = sorted((RAW / endpoint).glob("*.csv"))
    if not files:
        raise SystemExit(f"Khong co file trong {RAW / endpoint}. Chay collect_data.py truoc.")
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    return df, len(files)


def clean(df):
    n0 = len(df)
    df = df.sort_values("ts").drop_duplicates(subset="ts", keep="last")
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"])
    df["timestamp_local"] = pd.to_datetime(df["timestamp_local"])
    df["datetime_local"] = df["timestamp_utc"] + TZ_OFFSET
    return df.reset_index(drop=True), n0 - len(df)


def tz_check(df, name):
    """So sanh timestamp_local cua API voi UTC+7 va voi ts."""
    lines = []
    ts_utc = pd.to_datetime(df["ts"], unit="s")
    ok_ts = (ts_utc == df["timestamp_utc"]).mean() * 100
    diff = (df["timestamp_local"] - df["timestamp_utc"]).dt.total_seconds() / 3600
    lines.append(f"  ts (Unix) khop timestamp_utc: {ok_ts:.2f}% dong")
    lines.append(f"  timestamp_local - timestamp_utc (gio): "
                 + ", ".join(f"{k:+.0f}h: {v} dong" for k, v in diff.value_counts().items()))
    return lines


def gaps(df):
    full = pd.date_range(df["timestamp_utc"].min(), df["timestamp_utc"].max(), freq="h")
    missing = full.difference(df["timestamp_utc"])
    return full, missing


def gap_runs(missing, max_show=15):
    if len(missing) == 0:
        return []
    runs, start, prev = [], missing[0], missing[0]
    for t in missing[1:]:
        if t - prev != pd.Timedelta(hours=1):
            runs.append((start, prev))
            start = t
        prev = t
    runs.append((start, prev))
    runs.sort(key=lambda r: r[1] - r[0], reverse=True)
    out = [f"    {a:%Y-%m-%d %H:%M} -> {b:%Y-%m-%d %H:%M} UTC "
           f"({int((b - a) / pd.Timedelta(hours=1)) + 1} gio)" for a, b in runs[:max_show]]
    if len(runs) > max_show:
        out.append(f"    ... va {len(runs) - max_show} doan thieu khac")
    return out


def report(df, name, n_files, n_dup, cols):
    full, missing = gaps(df)
    L = [f"=== {name} ===",
         f"  So file thang: {n_files}",
         f"  So ban ghi sau khi bo trung lap: {len(df)} (bo {n_dup} dong trung ts)",
         f"  Khoang thoi gian (UTC):  {df['timestamp_utc'].min()} -> {df['timestamp_utc'].max()}",
         f"  Khoang thoi gian (gio HN): {df['datetime_local'].min()} -> {df['datetime_local'].max()}",
         f"  So gio ly thuyet: {len(full)}; thieu {len(missing)} gio "
         f"({len(missing) / len(full) * 100:.2f}%)"]
    L += tz_check(df, name)
    L += ["  Cac doan bi thieu dai nhat:"] + (gap_runs(missing) or ["    (khong thieu gio nao)"])
    cols = [c for c in cols if c in df.columns]
    na = df[cols].isna().sum()
    L.append("  Gia tri thieu (NaN) theo cot: "
             + (", ".join(f"{c}={v}" for c, v in na.items() if v) or "khong co"))
    if "revision_status" in df.columns:
        L.append("  revision_status: " + ", ".join(
            f"{k}={v}" for k, v in df["revision_status"].value_counts().items()))
    desc = df[cols].describe().T[["mean", "std", "min", "50%", "max"]].round(2)
    L.append("  Thong ke mo ta:")
    L += ["    " + s for s in desc.to_string().splitlines()]
    neg = {c: int((df[c] < 0).sum()) for c in cols if c not in ("dewpt", "temp", "app_temp")}
    neg = {c: v for c, v in neg.items() if v}
    L.append(f"  Gia tri am bat thuong: {neg if neg else 'khong co'}")
    return L


def monthly_counts(aq, w):
    a = aq.groupby(aq["datetime_local"].dt.to_period("M")).size().rename("airquality")
    b = w.groupby(w["datetime_local"].dt.to_period("M")).size().rename("weather")
    return pd.concat([a, b], axis=1).fillna(0).astype(int)


def main():
    aq_raw, n_aq = load("airquality")
    w_raw, n_w = load("hourly")
    aq, dup_aq = clean(aq_raw)
    w, dup_w = clean(w_raw)

    meta = [c for c in aq.columns if c.startswith("meta_")]
    aq_order = ["ts", "timestamp_utc", "datetime_local"] + AQ_COLS
    aq_out = aq[[c for c in aq_order if c in aq.columns]]
    w_order = ["ts", "timestamp_utc", "datetime_local"] + W_COLS + \
              ["weather_code", "weather_description", "pod", "revision_status"]
    w_out = w[[c for c in w_order if c in w.columns]]

    aq_out.to_csv(OUT / "airquality_hanoi.csv", index=False, encoding="utf-8")
    w_out.to_csv(OUT / "weather_hanoi.csv", index=False, encoding="utf-8")

    common = set(aq["ts"]) & set(w["ts"])
    L = ["BAO CAO KIEM TRA DU LIEU - TV1 (Thu thap du lieu)",
         "Nguon: Weatherbit API v2.0 /history/airquality va /history/hourly",
         "Toa do: lat=21.0285, lon=105.8542 (Ha Noi)",
         f"Thong tin tra ve tu API (airquality): " +
         "; ".join(f"{c[5:]}={aq[c].iloc[0]}" for c in meta),
         ""]
    L += report(aq, "CHAT LUONG KHONG KHI (airquality_hanoi.csv)", n_aq, dup_aq, AQ_COLS) + [""]
    L += report(w, "THOI TIET (weather_hanoi.csv)", n_w, dup_w, W_COLS) + [""]
    L += ["=== GHEP HAI BANG THEO ts ===",
          f"  So gio co ca hai bang: {len(common)}",
          f"  Chi co trong airquality: {len(set(aq['ts']) - set(w['ts']))}",
          f"  Chi co trong weather: {len(set(w['ts']) - set(aq['ts']))}", "",
          "=== SO BAN GHI THEO THANG (gio Ha Noi) ==="]
    L += ["  " + s for s in monthly_counts(aq, w).to_string().splitlines()]
    text = "\n".join(L)
    (OUT / "data_summary.txt").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
