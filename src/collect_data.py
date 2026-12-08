"""
TV1 - Thu thap du lieu Weatherbit cho de tai du bao PM2.5 theo gio tai Ha Noi.

- Goi 2 endpoint lich su: /history/airquality (chat luong khong khi) va
  /history/hourly (thoi tiet theo gio).
- Tai theo tung thang (moi lan goi 1 thang), luu moi thang thanh 1 file CSV
  trong data/raw/<endpoint>/YYYY-MM.csv -> chay lai se bo qua thang da tai
  (tiep tuc duoc neu het luot goi API hoac mat mang).
- Moi lan goi ghi 1 dong vao data/download_log.csv
  (ngay gio tai, endpoint, khoang thoi gian, so ban ghi, trang thai).
- API key doc tu file .env (bien WEATHERBIT_KEY), KHONG ghi trong ma nguon.

Cach chay:   python src/collect_data.py
Tuy chon:    python src/collect_data.py --start 2022-01-13 --end 2026-12-01
"""
import argparse
import calendar
import csv
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
LOG_FILE = ROOT / "data" / "download_log.csv"

LAT, LON = 21.0285, 105.8542          # Ha Noi (Ho Hoan Kiem)
BASE_URL = "https://api.weatherbit.io/v2.0/history/{endpoint}"
ENDPOINTS = ["airquality", "hourly"]
# Weatherbit chi co du lieu chat luong khong khi tu 13/01/2022
AQ_FIRST_DAY = date(2022, 1, 13)


def month_chunks(start: date, end: date):
    """Chia [start, end) thanh cac doan theo thang lich."""
    d = start
    while d < end:
        last = calendar.monthrange(d.year, d.month)[1]
        nxt = min(date(d.year, d.month, last) + timedelta(days=1), end)
        yield d, nxt
        d = nxt


def write_log(row: dict):
    new = not LOG_FILE.exists()
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys()))
        if new:
            w.writeheader()
        w.writerow(row)


def flatten_weather(df: pd.DataFrame) -> pd.DataFrame:
    """Cot 'weather' la dict {code, icon, description} -> tach thanh 3 cot."""
    if "weather" in df.columns:
        w = df["weather"].apply(lambda x: x if isinstance(x, dict) else {})
        df["weather_code"] = w.apply(lambda x: x.get("code"))
        df["weather_icon"] = w.apply(lambda x: x.get("icon"))
        df["weather_description"] = w.apply(lambda x: x.get("description"))
        df = df.drop(columns=["weather"])
    return df


def fetch_chunk(session, key, endpoint, s: date, e: date, retries=3):
    params = {"lat": LAT, "lon": LON, "start_date": s.isoformat(),
              "end_date": e.isoformat(), "key": key}
    for attempt in range(1, retries + 1):
        try:
            r = session.get(BASE_URL.format(endpoint=endpoint), params=params, timeout=90)
        except requests.RequestException as ex:
            print(f"   loi mang ({ex}); thu lai {attempt}/{retries}")
            time.sleep(5 * attempt)
            continue
        if r.status_code == 200:
            return r, r.json()
        if r.status_code in (500, 502, 503, 504):
            time.sleep(5 * attempt)
            continue
        return r, None
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=AQ_FIRST_DAY.isoformat())
    # mac dinh: tai den het ngay hom qua
    ap.add_argument("--end", default=date.today().isoformat(),
                    help="ngay ket thuc (khong bao gom)")
    ap.add_argument("--endpoints", nargs="+", default=ENDPOINTS)
    args = ap.parse_args()

    load_dotenv(ROOT / ".env")
    key = os.getenv("WEATHERBIT_KEY")
    if not key:
        sys.exit("Chua co WEATHERBIT_KEY trong file .env (xem readme.txt)")

    start = max(date.fromisoformat(args.start), AQ_FIRST_DAY)
    end = date.fromisoformat(args.end)
    session = requests.Session()

    for endpoint in args.endpoints:
        out_dir = RAW_DIR / endpoint
        out_dir.mkdir(parents=True, exist_ok=True)
        for s, e in month_chunks(start, end):
            out = out_dir / f"{s:%Y-%m-%d}_{e:%Y-%m-%d}.csv"
            if out.exists():
                print(f"[{endpoint}] {s} -> {e}: da co, bo qua")
                continue
            r, js = fetch_chunk(session, key, endpoint, s, e)
            remaining = r.headers.get("X-RateLimit-Remaining") if r is not None else None
            log = {"downloaded_at": datetime.now().isoformat(timespec="seconds"),
                   "endpoint": endpoint, "start_date": s.isoformat(),
                   "end_date": e.isoformat(), "rows": 0,
                   "status": r.status_code if r is not None else "network_error",
                   "rate_limit_remaining": remaining, "file": ""}
            if js is None:
                msg = r.text[:200] if r is not None else "khong ket noi duoc"
                print(f"[{endpoint}] {s} -> {e}: LOI {log['status']} - {msg}")
                write_log(log)
                if r is not None and r.status_code in (401, 403, 429):
                    sys.exit("Dung lai (het luot / key khong hop le). Chay lai sau de tai tiep.")
                continue
            df = pd.DataFrame(js.get("data", []))
            df = flatten_weather(df)
            # them thong tin tram/toa do tra ve de doi chieu
            for k in ("city_name", "timezone", "lat", "lon", "station_id", "sources"):
                if k in js:
                    v = js[k]
                    df[f"meta_{k}"] = ",".join(map(str, v)) if isinstance(v, list) else v
            df.to_csv(out, index=False, encoding="utf-8")
            log.update(rows=len(df), file=str(out.relative_to(ROOT)))
            write_log(log)
            print(f"[{endpoint}] {s} -> {e}: {len(df)} dong (con {remaining} luot)")
            time.sleep(0.5)


if __name__ == "__main__":
    main()
