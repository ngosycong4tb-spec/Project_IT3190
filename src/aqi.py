"""
TV4 - Tính chỉ số AQI theo chuẩn US EPA, NowCast 12h, phân loại 5 mức ô nhiễm
và đánh giá hiệu năng phân loại cho bài toán dự báo PM2.5 (1h - 7 ngày).

Cách chạy thử trên dữ liệu lịch sử của TV1:
    python src/aqi.py
    python src/aqi.py --plot-history

Cách chạy đánh giá đa mốc từ file dự đoán của TV3:
    python src/aqi.py --eval data/processed/test_predictions.csv
"""

import math
import os
from typing import Dict, List, Optional, Sequence, Union

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)

# ==============================================================================
# 1. BẢNG BREAKPOINT US EPA
# Mỗi tuple: (BP_Lo, BP_Hi, I_Lo, I_Hi)
# ==============================================================================
PM25_BREAKPOINTS_2012 = [
    (0.0, 12.0, 0, 50),
    (12.1, 35.4, 51, 100),
    (35.5, 55.4, 101, 150),
    (55.5, 150.4, 151, 200),
    (150.5, 250.4, 201, 300),
    (250.5, 350.4, 301, 400),
    (350.5, 500.4, 401, 500),
]

PM25_BREAKPOINTS_2024 = [
    (0.0, 9.0, 0, 50),
    (9.1, 35.4, 51, 100),
    (35.5, 55.4, 101, 150),
    (55.5, 125.4, 151, 200),
    (125.5, 225.4, 201, 300),
    (225.5, 325.4, 301, 500),
]

OTHER_EPA_BREAKPOINTS: Dict[str, List[tuple]] = {
    # PM10 (24h) - ug/m3 (cắt phần nguyên)
    "pm10": [
        (0, 54, 0, 50),
        (55, 154, 51, 100),
        (155, 254, 101, 150),
        (255, 354, 151, 200),
        (355, 424, 201, 300),
        (425, 504, 301, 400),
        (505, 604, 401, 500),
    ],
    # O3 (8h) - ppb (cắt phần nguyên)
    "o3_ppb": [
        (0, 54, 0, 50),
        (55, 70, 51, 100),
        (71, 85, 101, 150),
        (86, 105, 151, 200),
        (106, 200, 201, 300),
    ],
    # NO2 (1h) - ppb (cắt phần nguyên)
    "no2_ppb": [
        (0, 53, 0, 50),
        (54, 100, 51, 100),
        (101, 360, 101, 150),
        (361, 649, 151, 200),
        (650, 1249, 201, 300),
        (1250, 1649, 301, 400),
        (1650, 2049, 401, 500),
    ],
    # SO2 (1h) - ppb (cắt phần nguyên)
    "so2_ppb": [
        (0, 35, 0, 50),
        (36, 75, 51, 100),
        (76, 185, 101, 150),
        (186, 304, 151, 200),
        (305, 604, 201, 300),
        (605, 804, 301, 400),
        (805, 1004, 401, 500),
    ],
    # CO (8h) - ppm (cắt 1 chữ số thập phân)
    "co_ppm": [
        (0.0, 4.4, 0, 50),
        (4.5, 9.4, 51, 100),
        (9.5, 12.4, 101, 150),
        (12.5, 15.4, 151, 200),
        (15.5, 30.4, 201, 300),
        (30.5, 40.4, 301, 400),
        (40.5, 50.4, 401, 500),
    ],
}

TRUNCATE_DECIMALS = {
    "pm25": 1,
    "pm10": 0,
    "o3_ppb": 0,
    "no2_ppb": 0,
    "so2_ppb": 0,
    "co_ppm": 1,
}

# Phân loại 5 mức theo đề tài nhóm (gộp AQI > 200 vào mức "Rất xấu")
AQI_5_LEVELS = [
    {
        "level_id": 0,
        "label": "Tốt",
        "min_aqi": 0,
        "max_aqi": 50,
        "color": "#00E400",
        "advice": "Chất lượng không khí tốt, phù hợp mọi hoạt động ngoài trời.",
    },
    {
        "level_id": 1,
        "label": "Trung bình",
        "min_aqi": 51,
        "max_aqi": 100,
        "color": "#FFFF00",
        "advice": "Chấp nhận được; nhóm nhạy cảm nên hạn chế vận động mạnh ngoài trời.",
    },
    {
        "level_id": 2,
        "label": "Kém",
        "min_aqi": 101,
        "max_aqi": 150,
        "color": "#FF7E00",
        "advice": "Trẻ em, người già và người có bệnh hô hấp nên hạn chế ra ngoài.",
    },
    {
        "level_id": 3,
        "label": "Xấu",
        "min_aqi": 151,
        "max_aqi": 200,
        "color": "#FF0000",
        "advice": "Mọi người nên hạn chế hoạt động ngoài trời, đeo khẩu trang lọc bụi mịn.",
    },
    {
        "level_id": 4,
        "label": "Rất xấu",
        "min_aqi": 201,
        "max_aqi": 500,
        "color": "#8F3F97",
        "advice": "Cảnh báo sức khỏe nghiêm trọng: tránh ra ngoài, đóng kín cửa và lọc không khí.",
    },
]

LEVEL_NAMES = [item["label"] for item in AQI_5_LEVELS]
# Khớp đủ 10 mốc đánh giá của TV3 (bao gồm mốc ranh giới +42h giữa A+B và chỉ A)
KEY_HORIZONS = [1, 3, 6, 12, 24, 42, 48, 72, 120, 168]

MODEL_DISPLAY_NAMES = {
    "y_pred_persistence": "Persistence",
    "y_pred_climatology": "Climatology",
    "y_pred_lr": "Linear Regression",
    "y_pred_rf": "Random Forest",
    "y_pred_hgb": "HistGradientBoosting",
}

# Đồng bộ màu & kiểu nét với biểu đồ Chương 4 của TV3
MODEL_STYLE_MAP = {
    "y_pred_persistence": ("#7F7F7F", "--", "x"),
    "y_pred_climatology": ("#8C564B", ":", "^"),
    "y_pred_lr": ("#E63946", "-", "s"),
    "y_pred_rf": ("#1D3557", "-", "o"),
    "y_pred_hgb": ("#2A9D8F", "-", "D"),
}


def _display_model_name(model_col: str) -> str:
    return MODEL_DISPLAY_NAMES.get(model_col, model_col)


def _forecast_mode_label(model_col: str, horizon_h: int) -> str:
    if model_col in ("y_pred_persistence", "y_pred_climatology"):
        return "Baseline"
    if horizon_h <= 42:
        return "A+B (50/50)"
    if horizon_h <= 72:
        return "A"
    return "Climatology"


# ==============================================================================
# 2. HÀM TIỆN ÍCH & QUY ĐỔI ĐƠN VỊ (airquality_hanoi.csv đều là ug/m3)
# ==============================================================================
def truncate_value(value: float, decimals: int) -> float:
    """Cắt thập phân (không làm tròn lên) đúng quy định US EPA."""
    factor = 10 ** decimals
    return math.trunc(value * factor) / factor


def ugm3_to_ppb(ugm3: float, molar_mass: float) -> float:
    """Quy đổi ug/m3 sang ppb ở điều kiện chuẩn 25°C, 1 atm (V_mol = 24.45)."""
    return (ugm3 * 24.45) / molar_mass


def convert_gas_ugm3_to_epa(
    o3: Optional[float] = None,
    no2: Optional[float] = None,
    so2: Optional[float] = None,
    co: Optional[float] = None,
) -> Dict[str, Optional[float]]:
    """Đổi O3, NO2, SO2 (ug/m3 -> ppb) và CO (ug/m3 -> ppm)."""
    return {
        "o3_ppb": ugm3_to_ppb(o3, 48.00) if o3 is not None and not pd.isna(o3) else None,
        "no2_ppb": ugm3_to_ppb(no2, 46.01) if no2 is not None and not pd.isna(no2) else None,
        "so2_ppb": ugm3_to_ppb(so2, 64.07) if so2 is not None and not pd.isna(so2) else None,
        "co_ppm": (ugm3_to_ppb(co, 28.01) / 1000.0) if co is not None and not pd.isna(co) else None,
    }


def _get_breakpoints(pollutant: str, pm25_standard: str = "2012") -> List[tuple]:
    if pollutant == "pm25":
        if pm25_standard == "2024":
            return PM25_BREAKPOINTS_2024
        if pm25_standard == "2012":
            return PM25_BREAKPOINTS_2012
        raise ValueError("pm25_standard chỉ nhận '2012' hoặc '2024'")
    if pollutant not in OTHER_EPA_BREAKPOINTS:
        raise ValueError(f"Không hỗ trợ chất ô nhiễm: '{pollutant}'")
    return OTHER_EPA_BREAKPOINTS[pollutant]


# ==============================================================================
# 3. TÍNH AQI TỪNG CHẤT, AQI TỔNG HỢP & NOWCAST 12H
# ==============================================================================
O3_1H_BREAKPOINTS = [
    (125, 164, 101, 150),
    (165, 204, 151, 200),
    (205, 404, 201, 300),
    (405, 504, 301, 400),
    (505, 604, 401, 500),
]


def calculate_sub_aqi(
    concentration: Optional[float],
    pollutant: str,
    pm25_standard: str = "2012",
) -> float:
    """
    Tính chỉ số AQI phụ của 1 chất ô nhiễm.
    - Chặn giá trị âm về 0 (phòng trường hợp Hồi quy tuyến tính dự đoán âm).
    - Với O3 > 200 ppb, chuyển sang bảng O3 1 giờ theo quy định US EPA.
    - Chặn giá trị vượt ngưỡng cao nhất của bảng EPA về 500.
    """
    if concentration is None or pd.isna(concentration):
        return np.nan

    c = max(0.0, float(concentration))
    c_trunc = truncate_value(c, TRUNCATE_DECIMALS[pollutant])
    breakpoints = _get_breakpoints(pollutant, pm25_standard=pm25_standard)
    if pollutant == "o3_ppb" and c_trunc > 200:
        breakpoints = O3_1H_BREAKPOINTS

    for bp_lo, bp_hi, i_lo, i_hi in breakpoints:
        if bp_lo <= c_trunc <= bp_hi:
            aqi = ((i_hi - i_lo) / (bp_hi - bp_lo)) * (c_trunc - bp_lo) + i_lo
            return float(round(aqi))

    if c_trunc > breakpoints[-1][1]:
        return 500.0

    return np.nan


def pm25_to_aqi(pm25: Optional[float], pm25_standard: str = "2012") -> float:
    """Tính AQI nhanh chỉ từ PM2.5 (dùng cho kết quả dự đoán của TV3 và giao diện TV5)."""
    return calculate_sub_aqi(pm25, "pm25", pm25_standard=pm25_standard)


def calculate_composite_aqi(
    pm25: Optional[float] = None,
    pm10: Optional[float] = None,
    o3: Optional[float] = None,
    no2: Optional[float] = None,
    so2: Optional[float] = None,
    co: Optional[float] = None,
    pm25_standard: str = "2012",
) -> Dict[str, Union[float, str, None, Dict[str, float]]]:
    """
    Tính AQI tổng hợp = max(Sub-AQI của các chất).
    Tất cả đầu vào theo đơn vị ug/m3 giống hệt file data/airquality_hanoi.csv.
    """
    gas_epa = convert_gas_ugm3_to_epa(o3=o3, no2=no2, so2=so2, co=co)
    inputs = {"pm25": pm25, "pm10": pm10, **gas_epa}

    sub_aqis: Dict[str, float] = {}
    for pol, val in inputs.items():
        if val is not None and not pd.isna(val):
            sub_val = calculate_sub_aqi(val, pol, pm25_standard=pm25_standard)
            if not pd.isna(sub_val):
                sub_aqis[pol] = sub_val

    if not sub_aqis:
        return {"aqi": np.nan, "dominant_pollutant": None, "sub_aqis": {}}

    dominant = max(sub_aqis, key=sub_aqis.get)
    return {
        "aqi": sub_aqis[dominant],
        "dominant_pollutant": dominant,
        "sub_aqis": sub_aqis,
    }


def compute_nowcast_pm25(pm25_12h: Sequence[Optional[float]]) -> float:
    """
    Tính nồng độ PM2.5 NowCast theo chuẩn US EPA từ chuỗi 12 giờ gần nhất.
    Thứ tự đầu vào: từ CŨ NHẤT đến MỚI NHẤT [t-11, ..., t-1, t].
    """
    if len(pm25_12h) == 0:
        return np.nan

    recent_12 = list(pm25_12h[-12:])[::-1]  # index 0 là giờ mới nhất t

    # Quy tắc EPA: ít nhất 2 trong 3 giờ gần nhất phải hợp lệ
    valid_last_3 = sum(1 for x in recent_12[:3] if x is not None and not pd.isna(x))
    if valid_last_3 < 2:
        return np.nan

    valid_pairs = [
        (i, max(0.0, float(x)))
        for i, x in enumerate(recent_12)
        if x is not None and not pd.isna(x)
    ]
    values = [v for _, v in valid_pairs]
    c_max, c_min = max(values), min(values)
    if c_max == 0:
        return 0.0

    w = max(0.5, 1.0 - (c_max - c_min) / c_max)
    if math.isclose(w, 0.5):
        num = sum(v * (0.5 ** (i + 1)) for i, v in valid_pairs)
        den = sum(0.5 ** (i + 1) for i, _ in valid_pairs)
    else:
        num = sum(v * (w ** i) for i, v in valid_pairs)
        den = sum(w ** i for i, _ in valid_pairs)

    return truncate_value(num / den, 1)


def compute_nowcast_series(pm25_series: pd.Series) -> pd.Series:
    """Tính chuỗi PM2.5 NowCast trượt 12 giờ cho toàn bộ cột Series."""
    arr = pm25_series.to_numpy(dtype=float)
    out = np.full(len(arr), np.nan)
    for idx in range(len(arr)):
        start = max(0, idx - 11)
        out[idx] = compute_nowcast_pm25(arr[start : idx + 1])
    return pd.Series(out, index=pm25_series.index, name="pm25_nowcast")


# ==============================================================================
# 4. PHÂN LOẠI 5 MỨC Ô NHIỄM (CHUẨN CHO TV5 GẮN LÊN GIAO DIỆN)
# ==============================================================================
def classify_aqi(aqi: Optional[float]) -> Dict[str, Union[int, str, float]]:
    """Phân loại AQI thành 5 mức: Tốt, Trung bình, Kém, Xấu, Rất xấu."""
    if aqi is None or pd.isna(aqi):
        return {
            "aqi": np.nan,
            "level_id": -1,
            "label": "Không xác định",
            "color": "#CCCCCC",
            "advice": "Thiếu dữ liệu để đánh giá chất lượng không khí.",
        }

    val = max(0.0, float(aqi))
    for item in AQI_5_LEVELS:
        if val <= item["max_aqi"]:
            return {
                "aqi": int(round(val)),
                "level_id": item["level_id"],
                "label": item["label"],
                "color": item["color"],
                "advice": item["advice"],
            }

    last = AQI_5_LEVELS[-1]
    return {
        "aqi": int(round(val)),
        "level_id": last["level_id"],
        "label": last["label"],
        "color": last["color"],
        "advice": last["advice"],
    }


def predict_pm25_to_output(
    pm25: Optional[float],
    pm25_standard: str = "2012",
) -> Dict[str, Union[int, str, float]]:
    """Hàm 1-chạm cho TV5: nhập PM2.5 dự đoán -> trả về PM2.5, AQI, mức, màu, khuyến nghị."""
    aqi_val = pm25_to_aqi(pm25, pm25_standard=pm25_standard)
    res = classify_aqi(aqi_val)
    res["pm25"] = None if (pm25 is None or pd.isna(pm25)) else round(max(0.0, float(pm25)), 2)
    return res


# ==============================================================================
# 5. ĐÁNH GIÁ PHÂN LOẠI (ACCURACY, F1, CONFUSION MATRIX) TỪ 1H ĐẾN 7 NGÀY
# ==============================================================================
def evaluate_classification(
    y_true_pm25: Sequence[float],
    y_pred_pm25: Sequence[float],
    pm25_standard: str = "2012",
) -> dict:
    """Đánh giá phân loại 5 mức từ chuỗi PM2.5 thực tế và PM2.5 dự đoán."""
    y_true = np.array(
        [classify_aqi(pm25_to_aqi(v, pm25_standard))["level_id"] for v in y_true_pm25]
    )
    y_pred = np.array(
        [classify_aqi(pm25_to_aqi(v, pm25_standard))["level_id"] for v in y_pred_pm25]
    )

    mask = (y_true >= 0) & (y_pred >= 0)
    y_true, y_pred = y_true[mask], y_pred[mask]

    cm = confusion_matrix(y_true, y_pred, labels=[0, 1, 2, 3, 4])
    report = classification_report(
        y_true,
        y_pred,
        labels=[0, 1, 2, 3, 4],
        target_names=LEVEL_NAMES,
        zero_division=0,
        output_dict=True,
    )

    return {
        "n_samples": int(len(y_true)),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "confusion_matrix": cm,
        "report": report,
    }


def evaluate_multi_horizon(
    df_preds: pd.DataFrame,
    model_cols: List[str],
    true_col: str = "y_true_pm25",
    horizon_col: str = "horizon_h",
    pm25_standard: str = "2012",
    output_dir: str = "bao_cao/figures",
) -> pd.DataFrame:
    """
    Đánh giá đa mốc thời gian (1h -> 168h) từ bảng kết quả của TV3.
    Tự động lưu bảng CSV kết quả và các hình biểu đồ vào bao_cao/figures/.
    """
    os.makedirs(output_dir, exist_ok=True)
    rows = []

    available = sorted(df_preds[horizon_col].unique())
    horizons = [h for h in KEY_HORIZONS if h in available] or available

    for h in horizons:
        sub = df_preds[df_preds[horizon_col] == h]
        for model_col in model_cols:
            res = evaluate_classification(sub[true_col], sub[model_col], pm25_standard)
            mode_label = _forecast_mode_label(model_col, int(h))
            rows.append(
                {
                    "horizon_h": int(h),
                    "mode": mode_label,
                    "model": model_col,
                    "n_samples": res["n_samples"],
                    "accuracy": res["accuracy"],
                    "macro_f1": res["macro_f1"],
                    "weighted_f1": res["weighted_f1"],
                    "recall_xau": round(res["report"]["Xấu"]["recall"], 4),
                    "recall_rat_xau": round(res["report"]["Rất xấu"]["recall"], 4),
                }
            )
            if int(h) in [1, 24, 72, 168]:
                m_label = _display_model_name(model_col)
                suffix = " - Climatology" if (int(h) > 72 and model_col not in ("y_pred_persistence", "y_pred_climatology")) else ""
                _plot_cm(
                    res["confusion_matrix"],
                    title=f"Ma trận nhầm lẫn - {m_label} (+{int(h)}h{suffix})",
                    save_path=os.path.join(output_dir, f"cm_{model_col}_{int(h)}h.png"),
                )

    df_summary = pd.DataFrame(rows)
    df_summary.to_csv(os.path.join(output_dir, "tv4_metrics_by_horizon.csv"), index=False)
    _plot_horizon_curves(df_summary, os.path.join(output_dir, "tv4_horizon_curves.png"))
    return df_summary


def _plot_cm(cm: np.ndarray, title: str, save_path: str) -> None:
    plt.figure(figsize=(6.8, 5.4))
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Blues",
        xticklabels=LEVEL_NAMES,
        yticklabels=LEVEL_NAMES,
        annot_kws={"size": 10},
    )
    plt.xlabel("Nhãn dự đoán", fontsize=10.5)
    plt.ylabel("Nhãn thực tế", fontsize=10.5)
    plt.title(title, fontsize=11.5, fontweight="bold")
    plt.tight_layout()
    plt.savefig(save_path, dpi=200, bbox_inches="tight")
    plt.close()


def _plot_horizon_curves(df_summary: pd.DataFrame, save_path: str) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2))
    model_order = list(dict.fromkeys(df_summary["model"]))
    max_h = int(df_summary["horizon_h"].max()) if len(df_summary) else 0

    for model_name in model_order:
        grp = df_summary[df_summary["model"] == model_name].sort_values("horizon_h")
        color, ls, mk = MODEL_STYLE_MAP.get(model_name, (None, "-", "o"))
        label = _display_model_name(model_name)
        axes[0].plot(
            grp["horizon_h"],
            grp["accuracy"],
            color=color,
            linestyle=ls,
            marker=mk,
            linewidth=1.9,
            label=label,
        )
        axes[1].plot(
            grp["horizon_h"],
            grp["macro_f1"],
            color=color,
            linestyle=ls,
            marker=mk,
            linewidth=1.9,
            label=label,
        )

    for ax, metric in zip(axes, ["Accuracy", "Macro-F1"]):
        ax.set_title(f"{metric} phân loại 5 mức theo chân trời (1h – 7 ngày)", fontweight="bold")
        ax.set_xlabel("Chân trời dự báo h (giờ)")
        ax.set_ylabel(metric)
        ax.set_ylim(0, 1.10)
        if max_h >= 42:
            ax.axvline(42, color="#999999", linestyle="--", linewidth=1.0)
        if max_h >= 72:
            ax.axvline(72, color="#999999", linestyle="--", linewidth=1.0)
        if max_h >= 120:
            ax.text(21, 1.045, "A+B (50/50)", ha="center", va="center", fontsize=8.5, color="#555555")
            ax.text(57, 1.045, "Chỉ A", ha="center", va="center", fontsize=8.5, color="#555555")
            ax.text(120, 1.045, "Ngày 4–7: Climatology", ha="center", va="center", fontsize=8.5, color="#555555")
        ax.grid(True, linestyle="--", alpha=0.45)
        ax.legend(loc="lower left", fontsize=8.8)

    plt.tight_layout()
    plt.savefig(save_path, dpi=200, bbox_inches="tight")
    plt.close()


# ==============================================================================
# 6. VẼ BIỂU ĐỒ LỊCH SỬ & GIAO DIỆN DÒNG LỆNH (CHẠY NGAY + ĐÁNH GIÁ FILE TV3)
# ==============================================================================
def plot_historical_charts(
    csv_path: str = "data/airquality_hanoi.csv",
    output_dir: str = "bao_cao/figures",
    pm25_standard: str = "2012",
) -> None:
    """Vẽ 2 biểu đồ dữ liệu lịch sử Hà Nội (2022-2026) để chèn vào Mục 5.2 báo cáo."""
    os.makedirs(output_dir, exist_ok=True)
    df = pd.read_csv(csv_path).sort_values("ts").reset_index(drop=True)
    valid = df.dropna(subset=["pm25"]).copy()

    # --- Biểu đồ 1: Phân bố 5 mức AQI (từ PM2.5) ---
    aqi_vals = valid["pm25"].apply(lambda x: pm25_to_aqi(x, pm25_standard=pm25_standard))
    labels = aqi_vals.apply(lambda x: classify_aqi(x)["label"])
    counts = labels.value_counts().reindex(LEVEL_NAMES, fill_value=0)
    percents = counts / counts.sum() * 100
    colors = [item["color"] for item in AQI_5_LEVELS]

    plt.figure(figsize=(8.5, 5))
    bars = plt.bar(LEVEL_NAMES, counts.values, color=colors, edgecolor="#333333", linewidth=0.8)
    for bar, cnt, pct in zip(bars, counts.values, percents.values):
        plt.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 300,
            f"{cnt:,}\n({pct:.2f}%)",
            ha="center",
            va="bottom",
            fontsize=9.5,
            fontweight="bold",
        )
    plt.title(f"Phân bố 5 mức AQI từ PM2.5 tại Hà Nội (2022–2026, EPA {pm25_standard})")
    plt.xlabel("Mức chất lượng không khí")
    plt.ylabel("Số giờ quan sát")
    plt.ylim(0, counts.max() * 1.18)
    plt.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    path_1 = os.path.join(output_dir, "tv4_phan_bo_5_muc_lich_su.png")
    plt.savefig(path_1, dpi=200, bbox_inches="tight")
    plt.close()

    # --- Biểu đồ 2: Tỷ lệ chất gây ô nhiễm chính (AQI tổng hợp 6 chất) ---
    sample_comp = df.dropna(subset=["pm25", "pm10", "o3", "no2", "so2", "co"])
    dom_list = [
        calculate_composite_aqi(
            pm25=r.pm25, pm10=r.pm10, o3=r.o3, no2=r.no2, so2=r.so2, co=r.co,
            pm25_standard=pm25_standard,
        )["dominant_pollutant"]
        for r in sample_comp.itertuples(index=False)
    ]
    name_map = {
        "pm25": "PM2.5",
        "o3_ppb": "O₃",
        "so2_ppb": "SO₂",
        "pm10": "PM10",
        "no2_ppb": "NO₂",
        "co_ppm": "CO",
    }
    dom_counts = pd.Series(dom_list).map(name_map).value_counts()
    dom_pct = dom_counts / dom_counts.sum() * 100

    plt.figure(figsize=(8.5, 4.5))
    y_pos = np.arange(len(dom_counts))
    bars2 = plt.barh(y_pos, dom_pct.values, color="#2E86AB", edgecolor="#333333", linewidth=0.7)
    plt.yticks(y_pos, dom_counts.index)
    plt.gca().invert_yaxis()
    for bar, cnt, pct in zip(bars2, dom_counts.values, dom_pct.values):
        plt.text(
            bar.get_width() + 0.8,
            bar.get_y() + bar.get_height() / 2,
            f"{pct:.2f}% ({cnt:,} giờ)",
            va="center",
            fontsize=9.5,
        )
    plt.title(f"Tỷ lệ chất gây ô nhiễm chi phối AQI tổng hợp (Hà Nội 2022–2026, EPA {pm25_standard})")
    plt.xlabel("Tỷ lệ thời gian chi phối (%)")
    plt.xlim(0, 132)
    plt.grid(axis="x", linestyle="--", alpha=0.4)
    plt.tight_layout()
    path_2 = os.path.join(output_dir, "tv4_chat_o_nhiem_chinh.png")
    plt.savefig(path_2, dpi=200, bbox_inches="tight")
    plt.close()

    print(f"Đã lưu biểu đồ:\n  - {path_1}\n  - {path_2}")


def format_metrics_markdown(df_summary: pd.DataFrame) -> str:
    """Chuyển bảng kết quả đa mốc sang bảng Markdown để dán thẳng vào Mục 5.3 báo cáo."""
    lines = [
        "| Chân trời | Chế độ | Mô hình | Số mẫu | Accuracy | Macro-F1 | Weighted-F1 | Recall (Xấu) | Recall (Rất xấu) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    ml_cols = {"y_pred_lr", "y_pred_rf", "y_pred_hgb"}
    seen_clim_horizons = set()

    for r in df_summary.itertuples(index=False):
        h = int(r.horizon_h)
        h_label = f"+{h} giờ ({h // 24} ngày)" if (h >= 24 and h % 24 == 0) else f"+{h} giờ"
        mode_label = getattr(r, "mode", _forecast_mode_label(r.model, h))

        # Ngày 4–7 (h > 72): phương án nhóm dùng Climatology cho cả 3 mô hình ML -> gộp 1 dòng gọn
        if h > 72 and r.model in ml_cols:
            if h in seen_clim_horizons:
                continue
            seen_clim_horizons.add(h)
            model_label = "Hệ thống (Climatology)"
            mode_label = "Ngày 4–7"
        else:
            model_label = _display_model_name(r.model)

        lines.append(
            f"| {h_label} | {mode_label} | {model_label} | {r.n_samples:,} | {r.accuracy:.4f} | "
            f"{r.macro_f1:.4f} | {r.weighted_f1:.4f} | {r.recall_xau:.4f} | {r.recall_rat_xau:.4f} |"
        )
    return "\n".join(lines)


def verify_on_hanoi_data(csv_path: str = "data/airquality_hanoi.csv") -> None:
    """In thống kê đối chiếu chuẩn EPA 2012 vs 2024 và NowCast 12h trên dữ liệu TV1."""
    df = pd.read_csv(csv_path).sort_values("ts").reset_index(drop=True)
    valid = df.dropna(subset=["pm25", "aqi"]).copy()
    print(f"Đã đọc {len(df):,} dòng từ {csv_path} ({len(valid):,} dòng hợp lệ có pm25 & aqi).")

    for std in ["2012", "2024"]:
        aqi_pm25 = valid["pm25"].apply(lambda x: pm25_to_aqi(x, pm25_standard=std))
        mae_vs_wb = (aqi_pm25 - valid["aqi"]).abs().mean()
        exact_match = (aqi_pm25 == valid["aqi"]).mean() * 100
        print(f"\n--- Chuẩn EPA {std} (tính từ PM2.5 theo giờ) ---")
        print(f"So với cột 'aqi' của Weatherbit: MAE = {mae_vs_wb:.2f} điểm | Khớp chính xác = {exact_match:.2f}%")
        labels = aqi_pm25.apply(lambda x: classify_aqi(x)["label"])
        counts = labels.value_counts().reindex(LEVEL_NAMES, fill_value=0)
        pct = (counts / counts.sum() * 100).round(2)
        print(pd.DataFrame({"So_gio": counts, "Ty_le_%": pct}))

    # Đối chiếu EPA 2012 kết hợp NowCast 12 giờ (tái lập dòng 3 Bảng 6.3)
    nc_pm25 = compute_nowcast_series(df["pm25"])
    nc_aqi = nc_pm25.apply(lambda x: pm25_to_aqi(x, pm25_standard="2012"))
    mask_nc = df["aqi"].notna() & nc_aqi.notna()
    mae_nc = (nc_aqi[mask_nc] - df.loc[mask_nc, "aqi"]).abs().mean()
    exact_nc = (nc_aqi[mask_nc] == df.loc[mask_nc, "aqi"]).mean() * 100
    print(f"\n--- Chuẩn EPA 2012 + NowCast 12 giờ ({int(mask_nc.sum()):,} giờ hợp lệ) ---")
    print(f"So với cột 'aqi' của Weatherbit: MAE = {mae_nc:.2f} điểm | Khớp chính xác = {exact_nc:.2f}%")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="TV4 - Tính AQI, vẽ biểu đồ lịch sử và đánh giá dự báo TV3.")
    parser.add_argument("--plot-history", action="store_true", help="Vẽ 2 biểu đồ lịch sử vào bao_cao/figures/")
    parser.add_argument("--eval", type=str, default=None, help="Đường dẫn file CSV kết quả dự đoán từ TV3")
    parser.add_argument(
        "--models",
        nargs="+",
        default=None,
        help="Tên các cột dự đoán của TV3 (mặc định tự lấy Persistence, LR, RF, HGB nếu có)",
    )
    parser.add_argument("--true-col", type=str, default="y_true_pm25", help="Tên cột PM2.5 thực tế")
    parser.add_argument("--horizon-col", type=str, default="horizon_h", help="Tên cột chân trời dự báo (giờ)")
    parser.add_argument("--standard", type=str, default="2012", choices=["2012", "2024"], help="Chuẩn breakpoint EPA")
    parser.add_argument("--out-dir", type=str, default="bao_cao/figures", help="Thư mục lưu bảng và hình")
    args = parser.parse_args()

    if args.eval:
        df_preds = pd.read_csv(args.eval)
        if args.models:
            model_cols = args.models
        else:
            default_candidates = ["y_pred_persistence", "y_pred_lr", "y_pred_rf", "y_pred_hgb"]
            model_cols = [c for c in default_candidates if c in df_preds.columns]
            if not model_cols:
                raise ValueError("Không tìm thấy cột dự đoán trong file CSV; hãy truyền rõ --models ...")

        df_res = evaluate_multi_horizon(
            df_preds=df_preds,
            model_cols=model_cols,
            true_col=args.true_col,
            horizon_col=args.horizon_col,
            pm25_standard=args.standard,
            output_dir=args.out_dir,
        )
        print("\n=== BẢNG MARKDOWN SẴN ĐỂ DÁN VÀO MỤC 5.3 BÁO CÁO ===\n")
        print(format_metrics_markdown(df_res))
        print(f"\nĐã lưu bảng CSV và biểu đồ vào: {args.out_dir}")
    else:
        if os.path.exists("data/airquality_hanoi.csv"):
            verify_on_hanoi_data("data/airquality_hanoi.csv")
            if args.plot_history:
                plot_historical_charts("data/airquality_hanoi.csv", output_dir=args.out_dir, pm25_standard=args.standard)
        else:
            print("Hãy chạy lệnh từ thư mục gốc của repo (nơi chứa thư mục data/).")