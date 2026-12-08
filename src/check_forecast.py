"""
TV1 - CACH B: Gop va kiem tra du lieu du bao thoi tiet (Open-Meteo Previous Runs).

Dau vao : data/raw/forecast/*.csv
Dau ra  :
  data/forecast_hanoi.csv     moi gio 1 dong, khoa `ts` (UTC) giong 2 bang Cach A
  data/forecast_summary.txt   bao cao kiem tra

Ten cot: <bien>_d1 = du bao phat ra truoc ~1 ngay, <bien>_d2 = truoc ~2 ngay.
Chi giu cac gio tu luc co day du bien (khoang 01/2024); truoc do Open-Meteo
chi luu nhiet do.

Cach chay:   python src/check_forecast.py
"""
from datetime import timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "forecast"
OUT = ROOT / "data"


def main():
    files = sorted(RAW.glob("*.csv"))
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"])
    df = df.drop_duplicates("timestamp_utc").sort_values("timestamp_utc")
    df = df.rename(columns=lambda c: c.replace("_previous_day1", "_d1")
                                     .replace("_previous_day2", "_d2"))
    meta = df[["meta_grid_lat", "meta_grid_lon"]].iloc[0].tolist()
    df = df.drop(columns=["meta_grid_lat", "meta_grid_lon"])
    vals = [c for c in df.columns if c.endswith(("_d1", "_d2"))]
    n_all = len(df)

    # bo cac gio chua co du lieu (dau chuoi: chi co nhiet do; cuoi chuoi: tuong lai)
    full = df[vals].notna().all(axis=1)
    first, last = df.loc[full, "timestamp_utc"].min(), df.loc[full, "timestamp_utc"].max()
    df = df[(df["timestamp_utc"] >= first) & (df["timestamp_utc"] <= last)].copy()

    df.insert(0, "ts", (df["timestamp_utc"] - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1))
    df.insert(2, "datetime_local", df["timestamp_utc"] + timedelta(hours=7))
    df.to_csv(OUT / "forecast_hanoi.csv", index=False, encoding="utf-8")

    rng = pd.date_range(first, last, freq="h")
    missing = rng.difference(df["timestamp_utc"])
    na = df[vals].isna().sum()

    # doi chieu voi quan sat Weatherbit (Cach A) de biet sai so du bao
    comp = []
    wpath = OUT / "weather_hanoi.csv"
    if wpath.exists():
        w = pd.read_csv(wpath, usecols=["ts", "temp", "rh", "wind_spd", "precip", "pres"])
        m = df.merge(w, on="ts")
        for f, o in [("temperature_2m", "temp"), ("relative_humidity_2m", "rh"),
                     ("wind_speed_10m", "wind_spd"), ("precipitation", "precip"),
                     ("surface_pressure", "pres")]:
            for d in ("d1", "d2"):
                x = m[[f"{f}_{d}", o]].dropna()
                mae = (x.iloc[:, 0] - x.iloc[:, 1]).abs().mean()
                r = x.iloc[:, 0].corr(x.iloc[:, 1])
                comp.append(f"    {f}_{d:<3} vs {o:<9}: MAE={mae:.2f}, r={r:.3f}")
        comp.insert(0, f"  So gio ghep duoc voi weather_hanoi.csv: {len(m)}")

    L = ["BAO CAO KIEM TRA DU LIEU CACH B - DU BAO THOI TIET TRONG QUA KHU",
         "Nguon: Open-Meteo Previous Runs API (https://open-meteo.com), giay phep CC BY 4.0",
         f"Toa do yeu cau: 21.0285, 105.8542; o luoi mo hinh tra ve: {meta[0]}, {meta[1]}",
         "Mo hinh: 'best_match' (Open-Meteo tu chon mo hinh tot nhat cho vi tri)",
         "",
         f"So gio tai ve: {n_all}; giu lai (du tat ca bien): {len(df)}",
         f"Khoang thoi gian (UTC):     {first} -> {last}",
         f"Khoang thoi gian (gio HN):  {first + timedelta(hours=7)} -> {last + timedelta(hours=7)}",
         f"Gio bi thieu trong khoang: {len(missing)}",
         "Gia tri thieu theo cot: " + (", ".join(f"{c}={v}" for c, v in na.items() if v) or "khong co"),
         "", "Thong ke mo ta:"]
    L += ["  " + s for s in df[vals].describe().T[["mean", "std", "min", "50%", "max"]]
          .round(2).to_string().splitlines()]
    L += ["", "Doi chieu du bao voi quan sat Weatherbit (cang nho MAE / cang lon r cang tot):"] + comp
    text = "\n".join(L)
    (OUT / "forecast_summary.txt").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
