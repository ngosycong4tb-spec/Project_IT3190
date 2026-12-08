"""
TV1 - CACH B: Thu thap du lieu DU BAO THOI TIET trong qua khu (historical forecast).

Weatherbit khong cung cap Historical Forecast qua API (chi co dang bao cao
dat rieng), nen nhom dung Open-Meteo "Previous Runs API" (mien phi, khong can key):
    https://previous-runs-api.open-meteo.com/v1/forecast
Voi moi gio X, API tra ve gia tri DU BAO cho gio X duoc phat ra tu:
    *_previous_day1 : ban chay mo hinh cach X khoang 1 ngay (leadtime 24-47 gio)
    *_previous_day2 : ban chay mo hinh cach X khoang 2 ngay (leadtime 48-71 gio)
=> Tai thoi diem du bao t, ban du bao cho gio t+h (h <= 24) da ton tai,
   nen dung lam dac trung KHONG bi ro ri du lieu tuong lai (xem readme muc 5b).

Dau ra:
  data/raw/forecast/YYYY.csv          file tho theo nam
  data/forecast_download_log.csv      nhat ky tai (ngay gio tai, khoang ngay, so ban ghi)

Cach chay:   python src/collect_forecast.py
"""
import argparse
import csv
import time
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "forecast"
LOG_FILE = ROOT / "data" / "forecast_download_log.csv"

URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
LAT, LON = 21.0285, 105.8542
VARS = ["temperature_2m", "relative_humidity_2m", "precipitation",
        "wind_speed_10m", "wind_direction_10m", "surface_pressure",
        "cloud_cover", "shortwave_radiation"]
LEADS = ["previous_day1", "previous_day2"]
FIRST_DAY = date(2022, 1, 13)   # cung moc voi du lieu chat luong khong khi


def write_log(row):
    new = not LOG_FILE.exists()
    with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys()))
        if new:
            w.writeheader()
        w.writerow(row)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=FIRST_DAY.isoformat())
    ap.add_argument("--end", default=date.today().isoformat(), help="ngay cuoi (bao gom)")
    args = ap.parse_args()
    start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    hourly = ",".join(f"{v}_{l}" for v in VARS for l in LEADS)

    for year in range(start.year, end.year + 1):
        s = max(start, date(year, 1, 1))
        e = min(end, date(year, 12, 31))
        out = RAW_DIR / f"{s:%Y-%m-%d}_{e:%Y-%m-%d}.csv"
        if out.exists():
            print(f"[forecast] {s} -> {e}: da co, bo qua")
            continue
        r = requests.get(URL, params={
            "latitude": LAT, "longitude": LON, "hourly": hourly,
            "start_date": s.isoformat(), "end_date": e.isoformat(),
            "timezone": "GMT", "wind_speed_unit": "ms"}, timeout=180)
        log = {"downloaded_at": datetime.now().isoformat(timespec="seconds"),
               "source": "open-meteo previous-runs", "start_date": s.isoformat(),
               "end_date": e.isoformat(), "rows": 0, "status": r.status_code, "file": ""}
        if r.status_code != 200:
            print(f"[forecast] {s} -> {e}: LOI {r.status_code} - {r.text[:200]}")
            write_log(log)
            continue
        js = r.json()
        df = pd.DataFrame(js["hourly"]).rename(columns={"time": "timestamp_utc"})
        df["meta_grid_lat"], df["meta_grid_lon"] = js.get("latitude"), js.get("longitude")
        df.to_csv(out, index=False, encoding="utf-8")
        log.update(rows=len(df), file=str(out.relative_to(ROOT)))
        write_log(log)
        print(f"[forecast] {s} -> {e}: {len(df)} dong")
        time.sleep(1)


if __name__ == "__main__":
    main()
