"""
TV2 - Tiền xử lý và tạo đặc trưng cho bài toán dự báo PM2.5 theo giờ tại Hà Nội.

Đầu vào (do TV1 cung cấp, xem readme.txt):
    data/airquality_hanoi.csv   chất lượng không khí theo giờ (Weatherbit)
    data/weather_hanoi.csv      thời tiết quan sát theo giờ (Weatherbit)
    data/forecast_hanoi.csv     [Cách B] dự báo thời tiết trong quá khứ (Open-Meteo, cột *_d1, *_d2)

Đầu ra: data/processed/
    hourly_clean.csv        bảng theo giờ đã ghép + làm sạch (EDA của TV3, AQI của TV4)
    climatology.csv         PM2.5 thường gặp theo (tháng, giờ) - dùng cho ngày 4-7 (TV5)
    params.json             ngưỡng cắt học trên train, cột đặc trưng, quy tắc kết hợp A/B (TV5)
    preprocess_report.json  thống kê cho báo cáo + kết quả kiểm tra rò rỉ

Dữ liệu train/val/test cho từng mốc h KHÔNG ghi ra file (72 + 42 mốc sẽ rất nặng),
mà lấy trực tiếp trong code (dưới 1 giây mỗi mốc):
    from preprocess import load_dataset
    tr, va, te, cols = load_dataset("A", 24)      # Cách A, dự báo trước 24 giờ

Quy ước: dòng có chỉ số t (UTC) chỉ chứa thông tin đã biết tại t.
Nhãn y_pm25 = PM2.5 tại t + h. Đặc trưng lịch lấy theo thời điểm đích t + h (biết trước).

Chạy (từ thư mục gốc repo):
    python src/preprocess.py                          # sinh các file trên + kiểm tra rò rỉ
    python src/preprocess.py --export A_1 A_24 B_24   # xuất thêm CSV vài mốc để xem bằng Excel
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LOCAL_OFFSET = pd.Timedelta(hours=7)  # Asia/Ho_Chi_Minh, không có giờ mùa hè

# Mốc chia tập (UTC), dùng chung cho Cách A và B để so sánh công bằng.
# Test = 12 tháng cuối (đủ mọi mùa); val = 6 tháng trước đó.
VAL_START = "2025-06-01"
TEST_START = "2025-12-01"

POLLUTANTS = ["pm25", "pm10", "o3", "no2", "so2", "co"]
CLIP_COLS = ["pm10", "o3", "no2", "so2", "co"]  # KHÔNG cắt pm25 vì là biến mục tiêu
CLIP_QUANTILE = 0.999
WEATHER_VARS = ["temp", "rh", "dewpt", "pres", "wind_spd", "wind_dir", "precip",
                "clouds", "vis", "solar_rad"]

# Khoảng giá trị hợp lý về mặt vật lý (ngoài khoảng => lỗi => NaN)
VALID_RANGE = {
    "pm25": (0, 1000), "pm10": (0, 2000), "o3": (0, 1000), "no2": (0, 1000),
    "so2": (0, 1000), "co": (0, 50000),
    "temp": (-5, 50), "dewpt": (-30, 40), "rh": (0, 100), "pres": (850, 1100),
    "wind_spd": (0, 60), "wind_dir": (0, 360), "precip": (0, 300), "clouds": (0, 100),
    "vis": (0, 100), "solar_rad": (0, 1500),
}

# Cách B: biến dự báo Open-Meteo -> tên ngắn
FORECAST_VARS = {
    "temperature_2m": "temp", "relative_humidity_2m": "rh", "precipitation": "precip",
    "wind_speed_10m": "wind_spd", "wind_direction_10m": "wind_dir",
    "surface_pressure": "pres", "cloud_cover": "clouds", "shortwave_radiation": "solar_rad",
}

FFILL_LIMIT = 3                     # điền tiến tối đa 3 giờ liên tiếp
PM_LAGS = [0, 1, 2, 3, 6, 12, 24]   # lag 0 = giá trị đã quan sát tại t
ROLL_WINDOWS = [3, 6, 12, 24]


# --------------------------------------------------------------------------- #
# 1. Đọc dữ liệu
# --------------------------------------------------------------------------- #
def _hour_index(df: pd.DataFrame) -> pd.DataFrame:
    """Chỉ số = giờ UTC (không kèm tz), lấy từ ts (Unix) theo quy ước của TV1."""
    df = df.copy()
    if "ts" in df.columns:
        t = pd.to_datetime(df["ts"], unit="s")
    else:
        t = pd.to_datetime(df["timestamp_utc"])
    df.index = t.dt.floor("h").rename("time_utc")
    return df[~df.index.duplicated(keep="last")].sort_index()


def load_air_quality(path=DATA / "airquality_hanoi.csv") -> pd.DataFrame:
    return _hour_index(pd.read_csv(path))


def load_weather(path=DATA / "weather_hanoi.csv", report: dict | None = None) -> pd.DataFrame:
    df = _hour_index(pd.read_csv(path))
    if "revision_status" in df.columns:
        interim = df["revision_status"].eq("interim")
        if report is not None:
            report["weather_interim_rows_dropped"] = int(interim.sum())
        df = df[~interim]  # số liệu tạm thời / sau thời điểm tải (xem readme TV1 mục 7)
    return df


def load_forecast(path=DATA / "forecast_hanoi.csv", horizon: int = 1) -> pd.DataFrame:
    """Chọn bản dự báo phát ra đủ sớm theo quy tắc của TV1:
    _d1 (phát trước 24-47h) khi h <= 18; _d2 (48-71h) khi 18 < h <= 42."""
    if horizon <= 18:
        suffix = "_d1"
    elif horizon <= 42:
        suffix = "_d2"
    else:
        raise ValueError("Cách B chỉ hỗ trợ h <= 42 giờ")
    df = _hour_index(pd.read_csv(path))
    out = pd.DataFrame(index=df.index)
    for src, short in FORECAST_VARS.items():
        out[short] = pd.to_numeric(df[src + suffix], errors="coerce")
    rad = np.deg2rad(out.pop("wind_dir"))
    out["wind_u"] = -out["wind_spd"] * np.sin(rad)
    out["wind_v"] = -out["wind_spd"] * np.cos(rad)
    out.attrs["suffix"] = suffix
    return out


# --------------------------------------------------------------------------- #
# 2. Ghép bảng theo giờ + làm sạch
# --------------------------------------------------------------------------- #
def merge_hourly(aq: pd.DataFrame, wx: pd.DataFrame, report: dict) -> pd.DataFrame:
    aq_num = aq[[c for c in POLLUTANTS if c in aq.columns]].apply(pd.to_numeric, errors="coerce")
    if "aqi" in aq.columns:  # AQI do Weatherbit tính: giữ để TV4 đối chiếu, KHÔNG làm đặc trưng
        aq_num["wb_aqi"] = pd.to_numeric(aq["aqi"], errors="coerce")
    wx_num = wx[[c for c in WEATHER_VARS if c in wx.columns]].apply(pd.to_numeric, errors="coerce")

    start = max(aq_num.index.min(), wx_num.index.min())
    end = min(aq_num.index.max(), wx_num.index.max())
    full = pd.date_range(start, end, freq="h", name="time_utc")
    df = aq_num.join(wx_num, how="outer").reindex(full)
    df.insert(0, "time_local", df.index + LOCAL_OFFSET)
    report["merge"] = {
        "start_utc": str(start), "end_utc": str(end), "hours": int(len(full)),
        "hours_missing_aq": int((~full.isin(aq_num.index)).sum()),
        "hours_missing_weather": int((~full.isin(wx_num.index)).sum()),
    }
    return df


def clean_values(df: pd.DataFrame, report: dict) -> pd.DataFrame:
    df = df.copy()
    invalid = {}
    for col, (lo, hi) in VALID_RANGE.items():
        if col in df.columns:
            bad = (df[col] < lo) | (df[col] > hi)
            invalid[col] = int(bad.sum())
            df.loc[bad, col] = np.nan

    # Hướng gió là biến tròn (359° gần 1°) => đổi sang 2 thành phần u (đông-tây), v (bắc-nam)
    if {"wind_spd", "wind_dir"} <= set(df.columns):
        rad = np.deg2rad(df["wind_dir"])
        df["wind_u"] = -df["wind_spd"] * np.sin(rad)
        df["wind_v"] = -df["wind_spd"] * np.cos(rad)
        df = df.drop(columns=["wind_dir"])

    # Cờ đỉnh nhọn PM2.5 (Hampel, cửa sổ trung tâm 25h) - CHỈ để EDA, không sửa dữ liệu
    med = df["pm25"].rolling(25, center=True, min_periods=12).median()
    mad = (df["pm25"] - med).abs().rolling(25, center=True, min_periods=12).median()
    df["pm25_spike_flag"] = ((df["pm25"] - med).abs() > 6 * 1.4826 * mad.clip(lower=1)).astype(int)

    report["cleaning"] = {
        "out_of_range_set_to_nan": {k: v for k, v in invalid.items() if v},
        "pm25_spike_flagged": int(df["pm25_spike_flag"].sum()),
    }
    report["missing_after_merge"] = {
        c: int(df[c].isna().sum()) for c in df.columns
        if c not in ("time_local", "pm25_spike_flag") and df[c].isna().any()
    }
    report["pm25_gaps"] = gap_summary(df["pm25"])
    return df


def gap_summary(s: pd.Series) -> dict:
    isna = s.isna()
    grp = (isna != isna.shift()).cumsum()
    lengths = isna.groupby(grp).sum()[isna.groupby(grp).first()]
    if lengths.empty:
        return {"n_gaps": 0}
    return {"n_gaps": int(len(lengths)), "longest_gap_h": int(lengths.max()),
            "gaps_gt_3h": int((lengths > FFILL_LIMIT).sum())}


def fit_clip_caps(clean: pd.DataFrame, train_end: str) -> dict:
    """Ngưỡng cắt = phân vị 99,9 tính CHỈ trên giai đoạn train (giống fit scaler)."""
    train = clean[clean.index < pd.Timestamp(train_end)]
    return {c: float(train[c].quantile(CLIP_QUANTILE)) for c in CLIP_COLS if c in clean.columns}


# --------------------------------------------------------------------------- #
# 3. Tạo đặc trưng
# --------------------------------------------------------------------------- #
def build_features(clean: pd.DataFrame, horizon: int, caps: dict,
                   forecast: pd.DataFrame | None = None) -> pd.DataFrame:
    # Điền thiếu CHỈ bằng quá khứ (ffill). Không nội suy: nội suy dùng giá trị giờ sau => rò rỉ.
    f = clean.drop(columns=["time_local", "pm25_spike_flag", "wb_aqi"], errors="ignore")
    for c, cap in caps.items():
        f[c] = f[c].clip(upper=cap)
    f = f.ffill(limit=FFILL_LIMIT)

    out = pd.DataFrame(index=clean.index)
    pm = f["pm25"]
    for k in PM_LAGS:
        out[f"pm25_lag{k}"] = pm.shift(k)
    for w in ROLL_WINDOWS:  # cửa sổ kết thúc tại t
        out[f"pm25_mean{w}h"] = pm.rolling(w, min_periods=w).mean()
        out[f"pm25_std{w}h"] = pm.rolling(w, min_periods=w).std()
    out["pm25_max24h"] = pm.rolling(24, min_periods=24).max()
    out["pm25_diff1h"] = pm - pm.shift(1)
    out["pm25_diff24h"] = pm - pm.shift(24)

    # Nền bụi trung hạn 2-7 ngày (chỉ dùng quá khứ kết thúc tại t; min_periods=24 để ổn định ở biên)
    out["pm25_lag48"] = pm.shift(48)
    out["pm25_mean48h"] = pm.rolling(48, min_periods=24).mean()
    out["pm25_mean72h"] = pm.rolling(72, min_periods=24).mean()
    out["pm25_mean168h"] = pm.rolling(168, min_periods=24).mean()
    out["pm25_median168h"] = pm.rolling(168, min_periods=24).median()
    out["pm25_ratio_24_168"] = out["pm25_mean24h"] / out["pm25_mean168h"].clip(lower=1.0)
    out["pm25_diff_from_168"] = pm - out["pm25_mean168h"]

    for c in CLIP_COLS:
        out[f"{c}_lag0"] = f[c]
        out[f"{c}_lag1"] = f[c].shift(1)
    out["pm25_pm10_ratio"] = pm / f["pm10"].replace(0, np.nan)

    for c in ["temp", "rh", "dewpt", "pres", "wind_spd", "wind_u", "wind_v",
              "precip", "clouds", "vis", "solar_rad"]:
        if c in f.columns:
            out[f"{c}_lag0"] = f[c]
    for w in [3, 6, 24]:
        out[f"precip_sum{w}h"] = f["precip"].rolling(w, min_periods=w).sum()
    out["wind_spd_mean6h"] = f["wind_spd"].rolling(6, min_periods=6).mean()
    out["wind_spd_mean24h"] = f["wind_spd"].rolling(24, min_periods=12).mean()
    out["dewpt_dep_lag0"] = f["temp"] - f["dewpt"]
    out["temp_diff24h"] = f["temp"] - f["temp"].shift(24)
    out["pres_diff3h"] = f["pres"] - f["pres"].shift(3)
    out["pres_diff24h"] = f["pres"] - f["pres"].shift(24)

    target_utc = clean.index + pd.Timedelta(hours=horizon)

    # Cách B: dự báo thời tiết cho giờ đích t+h và tích lũy trên chặng (t+1..t+h), phát ra trước t
    if forecast is not None:
        fc = forecast.reindex(target_utc)
        for c in fc.columns:
            out[f"fc_{c}"] = fc[c].to_numpy()
        w_fc = max(1, horizon)
        out["fc_precip_sum_path"] = forecast["precip"].rolling(w_fc, min_periods=1).sum().reindex(target_utc).to_numpy()
        out["fc_wind_mean_path"] = forecast["wind_spd"].rolling(w_fc, min_periods=1).mean().reindex(target_utc).to_numpy()
        out["fc_wind_max_path"] = forecast["wind_spd"].rolling(w_fc, min_periods=1).max().reindex(target_utc).to_numpy()
        out["fc_wind_v_mean_path"] = forecast["wind_v"].rolling(w_fc, min_periods=1).mean().reindex(target_utc).to_numpy()
        out["fc_rh_mean_path"] = forecast["rh"].rolling(w_fc, min_periods=1).mean().reindex(target_utc).to_numpy()
        out["fc_temp_diff"] = out["fc_temp"] - out["temp_lag0"]
        out["fc_rh_diff"] = out["fc_rh"] - out["rh_lag0"]
        out["fc_pres_diff"] = out["fc_pres"] - out["pres_lag0"]
        out["fc_wind_spd_diff"] = out["fc_wind_spd"] - out["wind_spd_lag0"]

    # Lịch theo giờ Hà Nội của thời điểm đích (luôn biết trước)
    tl = target_utc + LOCAL_OFFSET
    out["hour_sin"] = np.sin(2 * np.pi * tl.hour / 24)
    out["hour_cos"] = np.cos(2 * np.pi * tl.hour / 24)
    out["month_sin"] = np.sin(2 * np.pi * (tl.month - 1) / 12)
    out["month_cos"] = np.cos(2 * np.pi * (tl.month - 1) / 12)
    out["dayofweek"] = tl.day_of_week
    out["is_weekend"] = (tl.day_of_week >= 5).astype(int)
    out["dry_season"] = np.isin(tl.month, [11, 12, 1, 2, 3]).astype(int)

    # Nhãn: PM2.5 gốc (đã loại lỗi, KHÔNG điền) tại t+h
    out.insert(0, "y_pm25", clean["pm25"].shift(-horizon))
    out.insert(0, "target_time_utc", target_utc)
    out.insert(0, "time_local", clean["time_local"])
    return out


def feature_columns(feat: pd.DataFrame) -> list[str]:
    return [c for c in feat.columns if c not in ("time_local", "target_time_utc", "y_pm25")]


def drop_incomplete(feat: pd.DataFrame, report: dict) -> pd.DataFrame:
    no_y = feat["y_pm25"].isna()
    no_x = feat[feature_columns(feat)].isna().any(axis=1)
    report["rows"] = {"hours_total": int(len(feat)), "dropped_missing_target": int(no_y.sum()),
                      "dropped_missing_features": int((no_x & ~no_y).sum())}
    feat = feat[~no_y & ~no_x]
    report["rows"]["rows_final"] = int(len(feat))
    return feat


def time_split(feat: pd.DataFrame, val_start=VAL_START, test_start=TEST_START):
    vs, ts = pd.Timestamp(val_start), pd.Timestamp(test_start)
    train = feat[(feat.index < vs) & (feat["target_time_utc"] < vs)]   # bỏ vùng đệm ở ranh giới
    val = feat[(feat.index >= vs) & (feat.index < ts) & (feat["target_time_utc"] < ts)]
    test = feat[feat.index >= ts]
    return train, val, test


# --------------------------------------------------------------------------- #
# 4. Kiểm tra rò rỉ
# --------------------------------------------------------------------------- #
def leakage_checks(clean, feat, splits, horizon, caps, forecast=None, n=5, seed=0) -> dict:
    """(a) Đổi toàn bộ dữ liệu SAU mốc c => mọi đặc trưng tại t <= c phải giữ nguyên.
       (b) Không đặc trưng nào trùng nhãn. (c) Các tập đúng thứ tự thời gian."""
    rng = np.random.default_rng(seed)
    base = build_features(clean, horizon, caps, forecast)
    cols = [c for c in feature_columns(base) if not c.startswith("fc_")]  # fc_* là dự báo cho t+h, được phép
    num = [c for c in clean.columns if c not in ("time_local", "pm25_spike_flag")]
    cuts = list(rng.integers(len(clean) // 4, len(clean) - 1, size=n))
    gaps = np.flatnonzero(clean["pm25"].isna().to_numpy() | clean["temp"].isna().to_numpy())
    gaps = gaps[gaps > 30]
    if len(gaps):
        cuts += list(rng.choice(gaps, size=min(n, len(gaps)), replace=False))
    res = {"future_perturbation_test": "PASS"}
    for c_pos in cuts:
        cut = clean.index[c_pos]
        pert = clean.copy()
        pert[num] = pert[num].astype(float)
        fut = pert.index > cut
        pert.loc[fut, num] = pert.loc[fut, num].to_numpy() * rng.uniform(0.2, 3.0, size=(fut.sum(), len(num)))
        p = build_features(pert, horizon, caps, forecast)
        a, b = base.loc[:cut, cols].to_numpy(float), p.loc[:cut, cols].to_numpy(float)
        if not np.allclose(a, b, equal_nan=True):
            bad = [c for c in cols if not np.allclose(base.loc[:cut, c].to_numpy(float),
                                                      p.loc[:cut, c].to_numpy(float), equal_nan=True)]
            res.update(future_perturbation_test="FAIL", failed_columns=bad, cutoff=str(cut))
            break

    all_cols = feature_columns(feat)
    corr = feat[all_cols].corrwith(feat["y_pm25"]).abs().sort_values(ascending=False)
    res["top_corr_with_target"] = {k: round(float(v), 3) for k, v in corr.head(5).items()}
    res["identical_to_target_test"] = "PASS" if (corr < 0.9999).all() else "FAIL"

    tr, va, te = splits
    ok = tr["target_time_utc"].max() < va.index.min() and va["target_time_utc"].max() < te.index.min()
    res["split_order_test"] = "PASS" if ok else "FAIL"
    return res


# --------------------------------------------------------------------------- #
# 5. Phương án dự báo cả tuần (nhóm chốt)
# --------------------------------------------------------------------------- #
# Chiến lược "trực tiếp": MỖI mốc h có một mô hình riêng (đã thử 1 mô hình chung có cột
# horizon: kém hơn rõ ở mốc gần, vd h=1 MAE 11,4 so với 8,9 của mô hình riêng).
#   h = 1..42  : trung bình 50/50 của mô hình A_h và mô hình B_h
#   h = 43..72 : chỉ mô hình A_h (không còn bản dự báo thời tiết phát đủ sớm)
#   h = 73..168: mức thường gặp theo mùa (climatology.csv), vì xa hơn ~3 ngày mô hình
#                không còn tốt hơn trung bình nhiều năm
MAX_H = {"A": 72, "B": 42}
WEEK_H = 168
COMBINE_RULE = [
    {"h_from": 1, "h_to": 42, "use": "0.5 * A + 0.5 * B"},
    {"h_from": 43, "h_to": 72, "use": "A"},
    {"h_from": 73, "h_to": WEEK_H, "use": "climatology: pm25_median theo (month, hour_local)"},
]

_CACHE: dict = {}


def prepare(val_start=VAL_START, report: dict | None = None):
    """Đọc + ghép + làm sạch + học ngưỡng cắt trên train. Kết quả được nhớ lại (cache)."""
    if val_start not in _CACHE:
        rep: dict = {}
        clean = clean_values(merge_hourly(load_air_quality(), load_weather(report=rep), rep), rep)
        caps = fit_clip_caps(clean, val_start)
        rep["clip_caps_p999_train"] = {k: round(v, 1) for k, v in caps.items()}
        rep["clipped_hours"] = {c: int((clean[c] > cap).sum()) for c, cap in caps.items()}
        _CACHE[val_start] = (clean, caps, rep)
    clean, caps, rep = _CACHE[val_start]
    if report is not None:
        report.update(rep)
    return clean, caps


def forecast_for(mode: str, h: int):
    """Cách B: bảng dự báo _d1 khi h <= 18, _d2 khi 18 < h <= 42. Cách A: None."""
    if mode != "B":
        return None
    if h > MAX_H["B"]:
        raise ValueError(f"Cách B chỉ có đến h = {MAX_H['B']}")
    key = ("fc", "_d1" if h <= 18 else "_d2")
    if key not in _CACHE:
        _CACHE[key] = load_forecast(horizon=h)
    return _CACHE[key]


def load_dataset(mode: str, h: int, val_start=VAL_START, test_start=TEST_START):
    """HÀM CHÍNH CHO TV3: trả về (train, val, test, feature_cols) cho Cách `mode` và mốc `h`.
    Ví dụ:  tr, va, te, cols = load_dataset("A", 24);  model.fit(tr[cols], tr["y_pm25"])"""
    if h > MAX_H[mode]:
        raise ValueError(f"Cách {mode} chỉ hỗ trợ h <= {MAX_H[mode]}")
    clean, caps = prepare(val_start)
    feat = drop_incomplete(build_features(clean, h, caps, forecast_for(mode, h)), {})
    tr, va, te = time_split(feat, val_start, test_start)
    return tr, va, te, feature_columns(feat)


def climatology(clean: pd.DataFrame, val_start=VAL_START) -> pd.DataFrame:
    """Mức PM2.5 thường gặp theo (tháng, giờ Hà Nội), chỉ tính trên giai đoạn train."""
    tr = clean[clean.index < pd.Timestamp(val_start)]
    g = tr.groupby([tr["time_local"].dt.month.rename("month"),
                    tr["time_local"].dt.hour.rename("hour_local")])["pm25"]
    return pd.DataFrame({"pm25_median": g.median(), "pm25_p25": g.quantile(0.25),
                         "pm25_p75": g.quantile(0.75), "pm25_mean": g.mean()}).round(1).reset_index()


# --------------------------------------------------------------------------- #
# 6. Dùng khi dự báo thật (TV5)
# --------------------------------------------------------------------------- #
def features_for_latest(aq: pd.DataFrame, wx: pd.DataFrame, params: dict, mode: str,
                        forecasts: dict | None = None) -> pd.DataFrame:
    """Đặc trưng tại giờ mới nhất có đủ dữ liệu; mỗi dòng ứng với một h = 1..MAX_H[mode].
    aq, wx: DataFrame thô đúng định dạng của TV1 (có cột ts). params: nội dung params.json.
    forecasts (Cách B): {"_d1": bảng, "_d2": bảng} như load_forecast trả về; thiếu dự báo => bỏ dòng.
    Dùng: X = features_for_latest(...);  với mỗi dòng, model_h.predict(X.loc[[i], params["feature_columns"][mode]])"""
    rep: dict = {}
    clean = clean_values(merge_hourly(_hour_index(aq), _hour_index(wx), rep), rep)
    cols = params["feature_columns"][mode]
    base = [c for c in cols if not c.startswith("fc_")]
    rows = []
    for h in range(1, MAX_H[mode] + 1):
        fc = None
        if mode == "B" and forecasts:
            fc = forecasts["_d1" if h <= 18 else "_d2"]
        feat = build_features(clean, h, params["clip_caps"], fc)
        ok = feat[base].dropna().index
        if len(ok) == 0:
            raise ValueError("Không đủ 24 giờ dữ liệu liên tục để tạo đặc trưng")
        row = feat.loc[[ok.max()]]
        row.insert(0, "horizon", h)
        rows.append(row)
    X = pd.concat(rows).dropna(subset=cols)
    X.insert(0, "target_time_local", X["target_time_utc"] + LOCAL_OFFSET)
    return X[["horizon", "target_time_local"] + cols]


# --------------------------------------------------------------------------- #
# 7. Chương trình chính
# --------------------------------------------------------------------------- #
def run_checks(val_start=VAL_START, test_start=TEST_START) -> dict:
    """Kiểm tra rò rỉ cho cả hai cách, ở mốc gần nhất và xa nhất."""
    clean, caps = prepare(val_start)
    res = {}
    for mode in ("A", "B"):
        for h in (1, MAX_H[mode]):
            fc = forecast_for(mode, h)
            f = drop_incomplete(build_features(clean, h, caps, fc), {})
            res[f"{mode}_h{h}"] = leakage_checks(clean, f, time_split(f, val_start, test_start), h, caps, fc)
    return res


def main(argv=None):
    p = argparse.ArgumentParser(description="TV2: tiền xử lý và tạo đặc trưng PM2.5 Hà Nội")
    p.add_argument("--export", nargs="*", default=[], metavar="MODE_H",
                   help="xuất thêm CSV cho vài mốc để xem bằng Excel, vd: --export A_1 A_24 B_24")
    p.add_argument("--val-start", default=VAL_START)
    p.add_argument("--test-start", default=TEST_START)
    p.add_argument("--out", default=str(DATA / "processed"))
    p.add_argument("--no-check", action="store_true", help="bỏ qua kiểm tra rò rỉ (chạy nhanh hơn)")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    report: dict = {"val_start_utc": a.val_start, "test_start_utc": a.test_start}
    clean, caps = prepare(a.val_start, report)
    clean.to_csv(out / "hourly_clean.csv")                                  # EDA (TV3), AQI (TV4)
    climatology(clean, a.val_start).to_csv(out / "climatology.csv", index=False)  # ngày 4-7 (TV5)

    params = {"val_start_utc": a.val_start, "test_start_utc": a.test_start, "max_horizon": MAX_H,
              "clip_caps": caps, "combine_rule": COMBINE_RULE, "feature_columns": {}}
    for mode in ("A", "B"):
        tr, va, te, cols = load_dataset(mode, 1, a.val_start, a.test_start)
        params["feature_columns"][mode] = cols
        report[f"splits_{mode}_h1"] = {n: int(len(d)) for n, d in zip(["train", "val", "test"], [tr, va, te])}
        report[f"n_features_{mode}"] = len(cols)
        print(f"[{mode}] h=1..{MAX_H[mode]}  dac_trung={len(cols)}  "
              f"(h=1: train={len(tr)} val={len(va)} test={len(te)})")
    (out / "params.json").write_text(json.dumps(params, ensure_ascii=False, indent=2), encoding="utf-8")

    for tag in a.export:
        mode, h = tag.split("_")
        d = out / f"{mode}_h{h}"
        d.mkdir(exist_ok=True)
        tr, va, te, cols = load_dataset(mode, int(h), a.val_start, a.test_start)
        for n, part in zip(["train", "val", "test"], [tr, va, te]):
            part.to_csv(d / f"{n}.csv")
        print(f"    da xuat {d}")

    failed = False
    if not a.no_check:
        report["leakage_checks"] = run_checks(a.val_start, a.test_start)
        for tag, c in report["leakage_checks"].items():
            ok = all(v == "PASS" for k, v in c.items() if k.endswith("_test"))
            failed |= not ok
            print(f"    kiem tra ro ri {tag}: {'DAT' if ok else 'KHONG DAT ' + str(c)}")
    (out / "preprocess_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
