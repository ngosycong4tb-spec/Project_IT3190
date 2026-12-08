================================================================================
 DO AN IT3190 - HOC MAY VA KHAI PHA DU LIEU - NHOM 19
 De tai: Du bao PM2.5 theo gio tai Ha Noi, tinh AQI va phan loai muc o nhiem
         (tot, trung binh, kem, xau, rat xau)
================================================================================

1. CAU TRUC THU MUC
--------------------------------------------------------------------------------
Nhom 19/
 |-- .env                  API key that (KHONG nop, KHONG dua len git)
 |-- .env.example          Mau file .env
 |-- requirements.txt      Thu vien Python can cai
 |-- readme.txt            File nay
 |-- src/
 |    |-- collect_data.py  [TV1] Tai du lieu tu Weatherbit API, luu CSV theo thang
 |    |-- check_data.py    [TV1] Gop file, kiem tra mui gio / gio thieu / NaN
 |    |-- collect_forecast.py [TV1] CACH B: tai du bao thoi tieu trong qua khu (Open-Meteo)
 |    |-- check_forecast.py   [TV1] CACH B: gop, kiem tra, doi chieu voi quan sat
 |    |-- ...              [TV2-TV5] tien xu ly, mo hinh, AQI, giao dien (bo sung)
 |-- data/
 |    |-- raw/airquality/  File CSV tho theo thang (dung nhu API tra ve)
 |    |-- raw/hourly/      File CSV tho theo thang (thoi tiet)
 |    |-- airquality_hanoi.csv   Bang chat luong khong khi theo gio (da gop, bo trung)
 |    |-- weather_hanoi.csv      Bang thoi tiet theo gio (da gop, bo trung)
 |    |-- download_log.csv       Nhat ky tai: ngay gio tai, khoang ngay, so ban ghi
 |    |-- data_summary.txt       Bao cao kiem tra du lieu
 |    |-- raw/forecast/          [Cach B] File CSV tho theo nam (Open-Meteo)
 |    |-- forecast_hanoi.csv     [Cach B] Du bao thoi tiet phat ra truoc 1 va 2 ngay
 |    |-- forecast_download_log.csv  [Cach B] Nhat ky tai
 |    |-- forecast_summary.txt   [Cach B] Bao cao kiem tra + doi chieu voi quan sat
 |-- bao_cao/
      |-- TV1_gioi_thieu_va_mo_ta_du_lieu.md   Chuong 1 + 2 cua bao cao

2. CAI DAT
--------------------------------------------------------------------------------
Yeu cau Python >= 3.10.
    pip install -r requirements.txt

3. CAU HINH API KEY (BAT BUOC)
--------------------------------------------------------------------------------
API key KHONG duoc ghi trong ma nguon. Cach cau hinh:
  (1) Dang ky tai khoan tai https://www.weatherbit.io, lay API key trong Dashboard.
  (2) Copy file .env.example thanh .env (cung thu muc voi readme.txt).
  (3) Sua dong trong .env:   WEATHERBIT_KEY=<api key cua ban>
Cac script doc key bang python-dotenv: os.getenv("WEATHERBIT_KEY").

4. THU THAP DU LIEU (TV1)
--------------------------------------------------------------------------------
    python src/collect_data.py                    # mac dinh: 13/01/2022 -> hom nay
    python src/collect_data.py --start 2024-01-01 --end 2024-03-01
    python src/check_data.py                      # gop + kiem tra -> data/*.csv

- Endpoint: https://api.weatherbit.io/v2.0/history/airquality
            https://api.weatherbit.io/v2.0/history/hourly
- Toa do: lat = 21.0285, lon = 105.8542 (Hoan Kiem, Ha Noi).
- Moi lan goi lay 1 thang; moi thang luu 1 file trong data/raw/. Chay lai script
  se bo qua file da co, nen co the tai tiep khi het luot (gioi han 1500 luot/ngay)
  hoac mat mang. Muon tai lai 1 thang thi xoa file thang do.
- Weatherbit chi co du lieu chat luong khong khi tu 13/01/2022.

Ket qua lan tai hien tai (ngay tai: 08/12/2026, xem data/download_log.csv):
  airquality_hanoi.csv : 42 961 ban ghi, 13/01/2022 00:00 -> 08/12/2026 00:00 (gio HN)
  weather_hanoi.csv    : 42 960 ban ghi, 13/01/2022 07:00 -> 08/12/2026 06:00 (gio HN)
  Khong thieu gio nao; 42 954 gio co o ca hai bang.

5. QUY UOC THOI GIAN / MUI GIO (QUAN TRONG KHI GHEP BANG)
--------------------------------------------------------------------------------
- Cot khoa de ghep hai bang: `ts` (Unix timestamp, UTC) hoac `timestamp_utc`.
- `datetime_local` = timestamp_utc + 7 gio (Asia/Ho_Chi_Minh, khong co gio mua he).
- Chu y: tham so start_date/end_date cua /history/airquality duoc hieu theo GIO
  DIA PHUONG (vd 2026-10-10 -> 2026-10-09 17:00 UTC den 2026-10-10 17:00 UTC,
  tra ve 25 dong vi lay ca 2 dau mut), con /history/hourly hieu theo UTC
  (00:00 -> 23:00 UTC). Vi vay KHONG ghep theo ngay/cot `datetime` cua API,
  phai ghep theo `ts`. check_data.py da bo cac dong trung `ts`.
- Cot `datetime` goc cua API (dang "2026-10-10:17") la gio UTC.

5b. CACH A VA CACH B
--------------------------------------------------------------------------------
- Cach A (chi dung quan sat): dau vao tai thoi diem t chi gom so lieu da quan sat
  den gio t (airquality_hanoi.csv + weather_hanoi.csv). Du lieu: 01/2022 -> 12/2026.
- Cach B (them du bao thoi tiet): ngoai dau vao Cach A, dung them ban DU BAO thoi
  tiet cho gio t+h da duoc phat ra truoc thoi diem t (forecast_hanoi.csv).
  * Weatherbit khong cung cap Historical Forecast qua API, nen lay tu Open-Meteo
    Previous Runs API (mien phi, khong can key, giay phep CC BY 4.0).
    Chay: python src/collect_forecast.py ; python src/check_forecast.py
  * Cot <bien>_d1: du bao phat ra truoc ~1 ngay (leadtime 24-47 gio);
    <bien>_d2: phat ra truoc ~2 ngay (48-71 gio). Bien: temperature_2m,
    relative_humidity_2m, precipitation, wind_speed_10m (m/s), wind_direction_10m,
    surface_pressure, cloud_cover, shortwave_radiation.
  * QUY TAC CHONG RO RI: khi du bao PM2.5 cho gio t+h, lay dong forecast co
    ts = ts(t+h). Dung *_d1 khi h <= 18 gio (de du thoi gian ban du bao duoc
    cong bo); dung *_d2 khi 18 < h <= 42. TUYET DOI khong dung cot quan sat
    cua weather_hanoi.csv tai gio t+h.
  * Khoang thoi gian: 20/01/2024 19:00 -> 09/12/2026 06:00 (gio HN), 25 284 gio,
    khong thieu. Truoc 01/2024 Open-Meteo chi luu nhiet do nen khong dung.
    => So sanh A va B cong bang: danh gia ca hai tren cung tap test (tu 2024).
  * Do chinh xac du bao so voi quan sat Weatherbit: nhiet do MAE 1.1 C (r=0.97),
    do am MAE 5.6% (r=0.85), ap suat r=0.99, gio r=0.57, mua r=0.26 (mua kho du bao).

6. MO TA COT
--------------------------------------------------------------------------------
airquality_hanoi.csv:
  ts, timestamp_utc, datetime_local
  aqi   AQI do Weatherbit tinh (thang US EPA)       [chi tham khao / doi chieu]
  pm25  PM2.5 (ug/m3)   <- BIEN MUC TIEU
  pm10  PM10 (ug/m3);  o3, no2, so2 (ug/m3);  co (ug/m3)
weather_hanoi.csv:
  temp, app_temp, dewpt (do C); rh (%); pres, slp (mb); wind_spd, wind_gust_spd (m/s);
  wind_dir (do); precip (mm/h); clouds (%); vis (km); uv; solar_rad, ghi, dni, dhi (W/m2);
  snow (mm); weather_code, weather_description; pod (d = ngay, n = dem);
  revision_status (final = da chot, interim = tam thoi).

7. LUU Y CHO CAC THANH VIEN KHAC (TV2 - TV5)
--------------------------------------------------------------------------------
- Du lieu la SO LIEU MO HINH (Weatherbit tong hop tu mo hinh CAMS/SILAM...),
  khong phai so do tram quan trac. Phai ghi ro trong bao cao.
- Bang weather co 144 dong `interim` o cuoi (gom ca vai gio sau thoi diem tai,
  tuc la so lieu tam/du bao) -> nen bo khi huan luyen.
- NaN: airquality pm25 = 2 dong, o3/no2/so2/co = 74 dong; weather ~4 dong/cot.
- Co gia tri cuc tri can xem xet (pm25 max 457, pm10 max 1103, co max 15956).
- Dau vao mo hinh chi duoc dung thong tin co tai thoi diem du bao (tranh ro ri).

8. BAO MAT VA NOP BAI
--------------------------------------------------------------------------------
- Khong nop file .env. Truoc khi nen ma nguon, kiem tra khong con API key trong code.
- Nop: ma nguon (file nen), readme.txt, bao cao PDF.
- Thu vien dung o phan thu thap du lieu: requests, pandas, python-dotenv.
- Nguon du lieu: Weatherbit API (Cach A) va Open-Meteo (Cach B, CC BY 4.0 -
  phai ghi nguon "Weather data by Open-Meteo.com" trong bao cao).
