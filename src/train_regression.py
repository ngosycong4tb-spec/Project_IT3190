"""
TV3 - Huấn luyện, tinh chỉnh và đánh giá các mô hình hồi quy dự báo PM2.5 tại Hà Nội.

Các mô hình so sánh:
  1. Persistence (Baseline ngây thơ): dự báo PM2.5(t+h) = PM2.5(t)
  2. Climatology (Trung bình theo mùa): dùng trung vị PM2.5 theo (tháng, giờ HN) trên tập train
  3. Linear Regression (Baseline bắt buộc): StandardScaler + LinearRegression
  4. Random Forest Regressor (Mô hình chính theo kế hoạch phân công)
  5. HistGradientBoostingRegressor (Mô hình mở rộng theo gợi ý TV2)

Phương án kết hợp của nhóm (theo src/preprocess.py):
  - h = 1..42  : trung bình 50/50 giữa Cách A (chỉ quan sát) và Cách B (thêm dự báo Open-Meteo)
  - h = 43..72 : chỉ dùng Cách A
  - h = 73..168: dùng Climatology (ngày 4..7)

Cách chạy (từ thư mục gốc repo):
  1) Đánh giá đầy đủ trên các mốc chính + vẽ biểu đồ + xuất CSV cho TV4 (~1-2 phút):
       python src/train_regression.py
  2) Bỏ qua bước tune siêu tham số để chạy nhanh hơn:
       python src/train_regression.py --skip-tune
  3) Huấn luyện đủ 114 mô hình (72 A + 42 B) và lưu ra thư mục models/ cho TV5:
       python src/train_regression.py --export-prod --prod-model rf
       python src/train_regression.py --export-prod --prod-model hgb
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

# Cho phép import preprocess.py dù chạy từ thư mục gốc hay thư mục src/
SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import preprocess as prep  # noqa: E402

PROCESSED_DIR = ROOT_DIR / "data" / "processed"
FIG_DIR = ROOT_DIR / "bao_cao" / "figures"
MODELS_DIR = ROOT_DIR / "models"

# Các mốc đánh giá chính (khớp KEY_HORIZONS của TV4 và bảng đối chiếu của TV2)
ML_EVAL_HORIZONS = [1, 3, 6, 12, 24, 42, 48, 72]
CLIM_ONLY_HORIZONS = [120, 168]
ALL_EVAL_HORIZONS = ML_EVAL_HORIZONS + CLIM_ONLY_HORIZONS

# Cấu hình mặc định tốt cho Random Forest (đã chốt từ tinh chỉnh trên tập Validation)
DEFAULT_RF_PARAMS = {
    "n_estimators": 150,
    "max_depth": 10,
    "min_samples_leaf": 10,
    "max_features": 0.5,
    "random_state": 42,
    "n_jobs": -1,
}

DEFAULT_HGB_PARAMS = {
    "max_iter": 300,
    "learning_rate": 0.05,
    "max_leaf_nodes": 31,
    "min_samples_leaf": 20,
    "random_state": 42,
}


# ==============================================================================
# 1. HÀM TÍNH CHỈ SỐ ĐÁNH GIÁ & TRA CỨU CLIMATOLOGY
# ==============================================================================
def regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """Tính 3 chỉ số bắt buộc: MAE, RMSE, R²."""
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_pred, dtype=float)
    return {
        "mae": round(float(mean_absolute_error(y_t, y_p)), 4),
        "rmse": round(float(np.sqrt(mean_squared_error(y_t, y_p))), 4),
        "r2": round(float(r2_score(y_t, y_p)), 4),
    }


def build_climatology_lookup(clim_df: pd.DataFrame) -> Dict[Tuple[int, int], float]:
    """Tạo từ điển tra nhanh (month, hour_local) -> pm25_median."""
    return {
        (int(r.month), int(r.hour_local)): float(r.pm25_median)
        for r in clim_df.itertuples(index=False)
    }


def predict_climatology(target_time_utc: pd.Series, lookup: Dict[Tuple[int, int], float]) -> np.ndarray:
    """Dự báo bằng trung vị theo (tháng, giờ Hà Nội) của giờ đích t+h."""
    target_local = pd.to_datetime(target_time_utc) + prep.LOCAL_OFFSET
    return np.array(
        [lookup[(int(m), int(hr))] for m, hr in zip(target_local.dt.month, target_local.dt.hour)],
        dtype=float,
    )


# ==============================================================================
# 2. KHỞI TẠO MÔ HÌNH & TINH CHỈNH SIÊU THAM SỐ RANDOM FOREST TRÊN TẬP VAL
# ==============================================================================
def make_model(model_name: str, rf_params: dict | None = None):
    if model_name == "lr":
        # Đúng quy ước TV2: chuẩn hóa đặc trưng bên trong pipeline, chỉ fit trên train
        return make_pipeline(StandardScaler(), LinearRegression())
    if model_name == "rf":
        params = dict(DEFAULT_RF_PARAMS)
        if rf_params:
            params.update(rf_params)
        return RandomForestRegressor(**params)
    if model_name == "hgb":
        return HistGradientBoostingRegressor(**DEFAULT_HGB_PARAMS)
    raise ValueError(f"Không hỗ trợ model_name='{model_name}'")


def tune_random_forest(horizon: int = 24) -> Tuple[dict, pd.DataFrame]:
    """
    Tinh chỉnh siêu tham số Random Forest trên tập Validation (01/06/2025 - 30/11/2025),
    tuyệt đối KHÔNG đụng vào tập Test để tránh rò rỉ dữ liệu.
    """
    print(f"\n=== TINH CHỈNH SIÊU THAM SỐ RANDOM FOREST (Cách A, h=+{horizon}h, đánh giá trên Val) ===")
    tr, va, _, cols = prep.load_dataset("A", horizon)

    grid = [
        {"max_depth": 10, "min_samples_leaf": 10, "max_features": 0.5},
        {"max_depth": 16, "min_samples_leaf": 10, "max_features": 0.5},
        {"max_depth": 16, "min_samples_leaf": 20, "max_features": 0.5},
        {"max_depth": 22, "min_samples_leaf": 10, "max_features": 0.5},
        {"max_depth": 16, "min_samples_leaf": 10, "max_features": "sqrt"},
        {"max_depth": None, "min_samples_leaf": 20, "max_features": 0.5},
    ]

    rows = []
    best_cfg = None
    best_val_mae = float("inf")

    for cfg in grid:
        params = {**DEFAULT_RF_PARAMS, "n_estimators": 100, **cfg}
        t0 = time.time()
        model = RandomForestRegressor(**params)
        model.fit(tr[cols], tr["y_pm25"])

        tr_m = regression_metrics(tr["y_pm25"], model.predict(tr[cols]))
        va_m = regression_metrics(va["y_pm25"], model.predict(va[cols]))
        sec = round(time.time() - t0, 1)

        row = {
            "max_depth": str(cfg["max_depth"]),
            "min_samples_leaf": cfg["min_samples_leaf"],
            "max_features": str(cfg["max_features"]),
            "train_mae": tr_m["mae"],
            "val_mae": va_m["mae"],
            "val_rmse": va_m["rmse"],
            "val_r2": va_m["r2"],
            "time_s": sec,
        }
        rows.append(row)
        print(
            f"  depth={str(cfg['max_depth']):>4} | leaf={cfg['min_samples_leaf']:>2} | "
            f"feat={str(cfg['max_features']):>4} -> Train MAE={tr_m['mae']:.2f} | "
            f"Val MAE={va_m['mae']:.2f}, RMSE={va_m['rmse']:.2f}, R2={va_m['r2']:.4f} ({sec}s)"
        )

        if va_m["mae"] < best_val_mae:
            best_val_mae = va_m["mae"]
            best_cfg = cfg

    best_params = {**DEFAULT_RF_PARAMS, **best_cfg}
    print(f"--> Chọn cấu hình tốt nhất cho RF: {best_cfg} (Val MAE={best_val_mae:.2f})")
    return best_params, pd.DataFrame(rows)


# ==============================================================================
# 3. HUẤN LUYỆN & ĐÁNH GIÁ ĐA MỐC (1H -> 168H)
# ==============================================================================
def run_evaluation(rf_params: dict) -> Tuple[pd.DataFrame, pd.DataFrame, dict]:
    """
    Huấn luyện và đánh giá trên toàn bộ các mốc chính (1h..168h).
    Trả về:
      - df_metrics: bảng tổng hợp MAE, RMSE, R² cho mọi mô hình & chế độ (A, B, Kết hợp)
      - df_tv4    : bảng dự đoán chi tiết trên tập Test đúng chuẩn --eval của TV4
      - artifacts : dữ liệu phụ để vẽ biểu đồ (Actual vs Pred, Feature Importance)
    """
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    clean, _ = prep.prepare()
    clim_df = prep.climatology(clean)
    clim_lookup = build_climatology_lookup(clim_df)

    metric_rows: List[dict] = []
    tv4_frames: List[pd.DataFrame] = []
    artifacts: dict = {"feature_importance": {}, "sample_preds": {}}

    print("\n=== HUẤN LUYỆN & ĐÁNH GIÁ TRÊN CÁC MỐC CHÍNH (TẬP TEST: 01/12/2025 -> 01/12/2026) ===")
    for h in ML_EVAL_HORIZONS:
        t0 = time.time()
        tr_a, va_a, te_a, cols_a = prep.load_dataset("A", h)
        has_b = h <= prep.MAX_H["B"]

        if has_b:
            tr_b, va_b, te_b, cols_b = prep.load_dataset("B", h)
            # Căn chỉnh đúng cùng tập thời điểm trên Test giữa A và B để so sánh công bằng
            common_idx = te_a.index.intersection(te_b.index)
            te_a_eval = te_a.loc[common_idx]
            te_b_eval = te_b.loc[common_idx]
        else:
            te_a_eval = te_a
            te_b_eval = None

        y_true = te_a_eval["y_pm25"].to_numpy(dtype=float)

        # 1) Baselines không cần học: Persistence & Climatology
        pred_pers = te_a_eval["pm25_lag0"].to_numpy(dtype=float)
        pred_clim = predict_climatology(te_a_eval["target_time_utc"], clim_lookup)

        for name, y_p in [("Persistence", pred_pers), ("Climatology", pred_clim)]:
            m = regression_metrics(y_true, y_p)
            metric_rows.append({
                "horizon_h": h, "mode": "Baseline", "model": name,
                "n_test": len(y_true), "train_mae": np.nan, "val_mae": np.nan,
                "test_mae": m["mae"], "test_rmse": m["rmse"], "test_r2": m["r2"],
                "neg_preds": 0,
            })

        # 2) Huấn luyện 3 thuật toán ML (LR, RF, HGB) cho Cách A (và Cách B nếu h <= 42)
        final_preds: Dict[str, np.ndarray] = {}

        for mkey, mlabel in [
            ("lr", "LinearRegression"),
            ("rf", "RandomForest"),
            ("hgb", "HistGradientBoosting"),
        ]:
            # --- Cách A ---
            model_a = make_model(mkey, rf_params=rf_params)
            model_a.fit(tr_a[cols_a], tr_a["y_pm25"])

            tr_mae_a = regression_metrics(tr_a["y_pm25"], np.clip(model_a.predict(tr_a[cols_a]), 0, None))["mae"]
            va_mae_a = regression_metrics(va_a["y_pm25"], np.clip(model_a.predict(va_a[cols_a]), 0, None))["mae"]

            raw_pred_a = model_a.predict(te_a_eval[cols_a])
            n_neg_a = int((raw_pred_a < 0).sum())
            pred_a = np.clip(raw_pred_a, 0.0, None)
            m_a = regression_metrics(y_true, pred_a)
            metric_rows.append({
                "horizon_h": h, "mode": "A", "model": mlabel,
                "n_test": len(y_true), "train_mae": tr_mae_a, "val_mae": va_mae_a,
                "test_mae": m_a["mae"], "test_rmse": m_a["rmse"], "test_r2": m_a["r2"],
                "neg_preds": n_neg_a,
            })

            # Lưu feature importance của Random Forest (Cách A) ở mốc +1h và +24h
            if mkey == "rf" and h in (1, 24):
                artifacts["feature_importance"][f"A_h{h}"] = pd.Series(
                    model_a.feature_importances_, index=cols_a
                ).sort_values(ascending=False)

            # --- Cách B & Kết hợp 50/50 (A+B) nếu h <= 42 ---
            if has_b:
                model_b = make_model(mkey, rf_params=rf_params)
                model_b.fit(tr_b[cols_b], tr_b["y_pm25"])

                tr_mae_b = regression_metrics(tr_b["y_pm25"], np.clip(model_b.predict(tr_b[cols_b]), 0, None))["mae"]
                va_mae_b = regression_metrics(va_b["y_pm25"], np.clip(model_b.predict(va_b[cols_b]), 0, None))["mae"]

                raw_pred_b = model_b.predict(te_b_eval[cols_b])
                n_neg_b = int((raw_pred_b < 0).sum())
                pred_b = np.clip(raw_pred_b, 0.0, None)
                m_b = regression_metrics(y_true, pred_b)
                metric_rows.append({
                    "horizon_h": h, "mode": "B", "model": mlabel,
                    "n_test": len(y_true), "train_mae": tr_mae_b, "val_mae": va_mae_b,
                    "test_mae": m_b["mae"], "test_rmse": m_b["rmse"], "test_r2": m_b["r2"],
                    "neg_preds": n_neg_b,
                })

                # Lưu feature importance của Random Forest (Cách B) ở mốc +24h để thấy vai trò fc_*
                if mkey == "rf" and h == 24:
                    artifacts["feature_importance"]["B_h24"] = pd.Series(
                        model_b.feature_importances_, index=cols_b
                    ).sort_values(ascending=False)

                # Kết hợp 50/50 đúng quy tắc nhóm chốt
                pred_comb = 0.5 * pred_a + 0.5 * pred_b
                m_c = regression_metrics(y_true, pred_comb)
                metric_rows.append({
                    "horizon_h": h, "mode": "A+B (50/50)", "model": mlabel,
                    "n_test": len(y_true), "train_mae": np.nan, "val_mae": np.nan,
                    "test_mae": m_c["mae"], "test_rmse": m_c["rmse"], "test_r2": m_c["r2"],
                    "neg_preds": 0,
                })
                final_preds[mkey] = pred_comb
            else:
                final_preds[mkey] = pred_a

        # Gom dữ liệu đầu ra chuẩn TV4
        target_local = pd.to_datetime(te_a_eval["target_time_utc"]) + prep.LOCAL_OFFSET
        frame = pd.DataFrame({
            "time_utc": te_a_eval.index.astype(str),
            "time_local": te_a_eval["time_local"].astype(str).values,
            "target_time_local": target_local.astype(str).values,
            "horizon_h": h,
            "y_true_pm25": np.round(y_true, 3),
            "y_pred_persistence": np.round(pred_pers, 3),
            "y_pred_climatology": np.round(pred_clim, 3),
            "y_pred_lr": np.round(final_preds["lr"], 3),
            "y_pred_rf": np.round(final_preds["rf"], 3),
            "y_pred_hgb": np.round(final_preds["hgb"], 3),
        })
        tv4_frames.append(frame)

        if h in (1, 24):
            artifacts["sample_preds"][h] = frame.copy()

        # In tiến độ gọn đẹp
        rf_m = regression_metrics(y_true, final_preds["rf"])
        lr_m = regression_metrics(y_true, final_preds["lr"])
        hgb_m = regression_metrics(y_true, final_preds["hgb"])
        tag = "A+B" if has_b else "A  "
        print(
            f"  h=+{h:>3}h [{tag}] | n={len(y_true):,} | "
            f"LR MAE={lr_m['mae']:5.2f} (R2={lr_m['r2']:+.3f}) | "
            f"RF MAE={rf_m['mae']:5.2f} (R2={rf_m['r2']:+.3f}) | "
            f"HGB MAE={hgb_m['mae']:5.2f} (R2={hgb_m['r2']:+.3f}) | {time.time() - t0:.1f}s"
        )

    # 3) Các mốc ngày 4..7 (h = 120h, 168h): theo phương án nhóm, dùng Climatology
    ts_test = pd.Timestamp(prep.TEST_START)
    for h in CLIM_ONLY_HORIZONS:
        sub = clean[["time_local", "pm25"]].copy()
        sub["target_time_utc"] = sub.index + pd.Timedelta(hours=h)
        sub["y_pm25"] = sub["pm25"].shift(-h)
        sub = sub[(sub.index >= ts_test) & sub["pm25"].notna() & sub["y_pm25"].notna()]

        y_true = sub["y_pm25"].to_numpy(dtype=float)
        pred_pers = sub["pm25"].to_numpy(dtype=float)
        pred_clim = predict_climatology(sub["target_time_utc"], clim_lookup)

        for name, y_p in [("Persistence", pred_pers), ("Climatology", pred_clim)]:
            m = regression_metrics(y_true, y_p)
            metric_rows.append({
                "horizon_h": h, "mode": "Baseline", "model": name,
                "n_test": len(y_true), "train_mae": np.nan, "val_mae": np.nan,
                "test_mae": m["mae"], "test_rmse": m["rmse"], "test_r2": m["r2"],
                "neg_preds": 0,
            })

        target_local = pd.to_datetime(sub["target_time_utc"]) + prep.LOCAL_OFFSET
        frame = pd.DataFrame({
            "time_utc": sub.index.astype(str),
            "time_local": sub["time_local"].astype(str).values,
            "target_time_local": target_local.astype(str).values,
            "horizon_h": h,
            "y_true_pm25": np.round(y_true, 3),
            "y_pred_persistence": np.round(pred_pers, 3),
            "y_pred_climatology": np.round(pred_clim, 3),
            # Ngày 4..7 phương án hệ thống dùng Climatology cho cả 3 cột để TV4 đánh giá trọn vẹn 1h..168h
            "y_pred_lr": np.round(pred_clim, 3),
            "y_pred_rf": np.round(pred_clim, 3),
            "y_pred_hgb": np.round(pred_clim, 3),
        })
        tv4_frames.append(frame)

        cm = regression_metrics(y_true, pred_clim)
        pm = regression_metrics(y_true, pred_pers)
        print(
            f"  h=+{h:>3}h [Clm] | n={len(y_true):,} | "
            f"Persistence MAE={pm['mae']:5.2f} | Climatology MAE={cm['mae']:5.2f} (R2={cm['r2']:+.3f})"
        )

    df_metrics = pd.DataFrame(metric_rows)
    df_tv4 = pd.concat(tv4_frames, ignore_index=True)

    # Lưu kết quả CSV
    df_metrics.to_csv(FIG_DIR / "tv3_regression_metrics.csv", index=False)
    df_tv4.to_csv(PROCESSED_DIR / "test_predictions.csv", index=False)
    print(f"\nĐã lưu bảng metrics: {FIG_DIR / 'tv3_regression_metrics.csv'}")
    print(f"Đã lưu file dự đoán chuẩn TV4: {PROCESSED_DIR / 'test_predictions.csv'}")

    return df_metrics, df_tv4, artifacts


# ==============================================================================
# 4. VẼ BIỂU ĐỒ KẾT QUẢ HỒI QUY CHO CHƯƠNG 4 BÁO CÁO
# ==============================================================================
def plot_all_results(df_metrics: pd.DataFrame, artifacts: dict) -> None:
    sns.set_theme(style="whitegrid", font_scale=1.02)
    plt.rcParams["axes.unicode_minus"] = False

    # --- Biểu đồ 1: MAE, RMSE, R² theo chân trời dự báo (1h -> 72h & 168h) ---
    # Chọn chế độ cuối cùng của từng mốc: A+B (h<=42), A (43..72), Baseline cho Pers/Clim
    best_mode_rows = []
    for h in ALL_EVAL_HORIZONS:
        sub_h = df_metrics[df_metrics["horizon_h"] == h]
        for bname in ("Persistence", "Climatology"):
            best_mode_rows.append(sub_h[sub_h["model"] == bname])
        if h <= 42:
            best_mode_rows.append(sub_h[sub_h["mode"] == "A+B (50/50)"])
        elif h <= 72:
            best_mode_rows.append(sub_h[sub_h["mode"] == "A"])
    df_curve = pd.concat(best_mode_rows, ignore_index=True)

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
    style_map = {
        "Persistence": ("#7F7F7F", "--", "x"),
        "Climatology": ("#8C564B", ":", "^"),
        "LinearRegression": ("#E63946", "-", "s"),
        "RandomForest": ("#1D3557", "-", "o"),
        "HistGradientBoosting": ("#2A9D8F", "-", "D"),
    }
    for ax, (col, title, ylabel) in zip(axes, [
        ("test_mae", "MAE theo chân trời dự báo", "MAE (µg/m³)"),
        ("test_rmse", "RMSE theo chân trời dự báo", "RMSE (µg/m³)"),
        ("test_r2", "R² theo chân trời dự báo", "R²"),
    ]):
        for mname, (color, ls, mk) in style_map.items():
            g = df_curve[df_curve["model"] == mname].sort_values("horizon_h")
            ax.plot(g["horizon_h"], g[col], label=mname, color=color, linestyle=ls, marker=mk, linewidth=1.9)
        ax.set_title(title)
        ax.set_xlabel("Chân trời dự báo h (giờ)")
        ax.set_ylabel(ylabel)
        ax.axvline(42, color="#BBBBBB", linestyle="--", linewidth=1)
        ax.axvline(72, color="#BBBBBB", linestyle="--", linewidth=1)
        ax.legend(fontsize=8.5)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "tv3_metrics_by_horizon.png", dpi=150, bbox_inches="tight")
    plt.close()

    # --- Biểu đồ 2: So sánh Cách A vs Cách B vs Kết hợp 50/50 (h = 1..42h) ---
    sub_ab = df_metrics[(df_metrics["horizon_h"] <= 42) & (df_metrics["model"].isin(["LinearRegression", "RandomForest", "HistGradientBoosting"]))]
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.6), sharey=True)
    for ax, mname in zip(axes, ["LinearRegression", "RandomForest", "HistGradientBoosting"]):
        g = sub_ab[sub_ab["model"] == mname]
        for mode, col, mk in [("A", "#457B9D", "o"), ("B", "#F4A261", "s"), ("A+B (50/50)", "#2A9D8F", "D")]:
            gm = g[g["mode"] == mode].sort_values("horizon_h")
            ax.plot(gm["horizon_h"], gm["test_mae"], marker=mk, linewidth=2, color=col, label=mode)
        ax.set_title(f"{mname}: Cách A vs B vs 50/50")
        ax.set_xlabel("Chân trời h (giờ)")
        ax.legend()
    axes[0].set_ylabel("Test MAE (µg/m³)")
    plt.tight_layout()
    plt.savefig(FIG_DIR / "tv3_compare_A_vs_B.png", dpi=150, bbox_inches="tight")
    plt.close()

    # --- Biểu đồ 3: Thực tế vs Dự đoán (+1h và +24h: chuỗi 1 tuần mùa đông + scatter) ---
    if 1 in artifacts["sample_preds"] and 24 in artifacts["sample_preds"]:
        fig, axes = plt.subplots(2, 2, figsize=(14, 9))
        for row_idx, h in enumerate([1, 24]):
            fr = artifacts["sample_preds"][h].copy()
            fr["target_dt"] = pd.to_datetime(fr["target_time_local"])
            # Chọn 1 tuần mùa đông (7 ngày = 168 giờ) trong tháng 1/2026 để thấy rõ biến động
            week = fr[(fr["target_dt"] >= "2026-01-10") & (fr["target_dt"] < "2026-01-17")]
            if len(week) < 50:
                week = fr.iloc[:168]

            ax_ts = axes[row_idx, 0]
            ax_ts.plot(week["target_dt"], week["y_true_pm25"], label="Thực tế", color="#111111", linewidth=2)
            ax_ts.plot(week["target_dt"], week["y_pred_lr"], label="Linear Regression", color="#E63946", linestyle="--", alpha=0.8)
            ax_ts.plot(week["target_dt"], week["y_pred_rf"], label="Random Forest", color="#1D3557", linewidth=1.6)
            ax_ts.set_title(f"Chuỗi 7 ngày (tháng 01/2026) — Mốc +{h}h")
            ax_ts.set_ylabel("PM2.5 (µg/m³)")
            ax_ts.tick_params(axis="x", rotation=25)
            ax_ts.legend(fontsize=8.5)

            ax_sc = axes[row_idx, 1]
            ax_sc.scatter(fr["y_true_pm25"], fr["y_pred_rf"], s=6, alpha=0.2, color="#1D3557", label="Random Forest")
            lim = max(fr["y_true_pm25"].quantile(0.995), fr["y_pred_rf"].max()) * 1.05
            ax_sc.plot([0, lim], [0, lim], "r--", linewidth=1.4, label="Đường lý tưởng y = x")
            ax_sc.set_xlim(0, lim)
            ax_sc.set_ylim(0, lim)
            ax_sc.set_title(f"Scatter Thực tế vs Random Forest — Mốc +{h}h")
            ax_sc.set_xlabel("PM2.5 thực tế (µg/m³)")
            ax_sc.set_ylabel("PM2.5 dự đoán (µg/m³)")
            ax_sc.legend(fontsize=8.5)

        plt.tight_layout()
        plt.savefig(FIG_DIR / "tv3_actual_vs_pred.png", dpi=150, bbox_inches="tight")
        plt.close()

    # --- Biểu đồ 4: Top 15 Feature Importances của Random Forest ---
    fi_keys = [k for k in ("A_h1", "A_h24", "B_h24") if k in artifacts["feature_importance"]]
    if fi_keys:
        fig, axes = plt.subplots(1, len(fi_keys), figsize=(5.5 * len(fi_keys), 5.5))
        if len(fi_keys) == 1:
            axes = [axes]
        titles = {
            "A_h1": "Top 15 đặc trưng — RF Cách A (+1h)",
            "A_h24": "Top 15 đặc trưng — RF Cách A (+24h)",
            "B_h24": "Top 15 đặc trưng — RF Cách B (+24h)",
        }
        for ax, key in zip(axes, fi_keys):
            top15 = artifacts["feature_importance"][key].head(15)[::-1]
            colors = ["#E63946" if c.startswith("fc_") else "#2E86AB" for c in top15.index]
            ax.barh(top15.index, top15.values, color=colors)
            ax.set_title(titles[key])
            ax.set_xlabel("Độ quan trọng (Importance)")
        plt.tight_layout()
        plt.savefig(FIG_DIR / "tv3_feature_importance.png", dpi=150, bbox_inches="tight")
        plt.close()

    print(f"Đã lưu 4 biểu đồ kết quả hồi quy vào: {FIG_DIR}")


def print_markdown_summary(df_metrics: pd.DataFrame) -> None:
    """In bảng Markdown gọn đẹp để dán thẳng vào Chương 4 báo cáo."""
    print("\n=== BẢNG MARKDOWN SẴN ĐỂ DÁN VÀO CHƯƠNG 4 BÁO CÁO (PHƯƠNG ÁN KẾT HỢP) ===\n")
    print("| Chân trời | Mô hình | Chế độ | Test MAE | Test RMSE | Test R² |")
    print("|---|---|---|---|---|---|")
    for h in ALL_EVAL_HORIZONS:
        sub = df_metrics[df_metrics["horizon_h"] == h]
        target_mode = "A+B (50/50)" if h <= 42 else ("A" if h <= 72 else "Baseline")
        picked = sub[(sub["mode"] == target_mode) | (sub["model"].isin(["Persistence", "Climatology"]))]
        for r in picked.itertuples(index=False):
            print(
                f"| +{r.horizon_h}h | {r.model} | {r.mode} | "
                f"{r.test_mae:.2f} | {r.test_rmse:.2f} | {r.test_r2:.4f} |"
            )


# ==============================================================================
# 5. HUẤN LUYỆN ĐẦY ĐỦ 114 MÔ HÌNH & LƯU CHO TV5 (PRODUCTION)
# ==============================================================================
def export_production_models(prod_model: str, rf_params: dict) -> None:
    """
    Train toàn bộ 72 mô hình Cách A (h=1..72) và 42 mô hình Cách B (h=1..42)
    trên (Train + Val) hoặc Train, lưu bằng joblib vào models/ để TV5 nạp lên giao diện.
    """
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"\n=== XUẤT ĐẦY ĐỦ 114 MÔ HÌNH ({prod_model.upper()}) RA {MODELS_DIR} CHO TV5 ===")

    t_start = time.time()
    feature_cols: Dict[str, List[str]] = {}
    total = prep.MAX_H["A"] + prep.MAX_H["B"]
    done = 0

    for mode in ("A", "B"):
        for h in range(1, prep.MAX_H[mode] + 1):
            tr, va, _, cols = prep.load_dataset(mode, h)
            feature_cols[mode] = cols
            # Khi xuất bản chạy thật cho TV5, có thể fit trên gộp train+val (trước test)
            train_full = pd.concat([tr, va], axis=0)

            model = make_model(prod_model, rf_params=rf_params)
            model.fit(train_full[cols], train_full["y_pm25"])

            fname = f"{prod_model}_{mode}_h{h:02d}.joblib"
            joblib.dump(model, MODELS_DIR / fname, compress=3)
            done += 1
            if done % 15 == 0 or done == total:
                print(f"  Tiến độ: {done}/{total} mô hình ({time.time() - t_start:.1f}s)")

    meta = {
        "model_type": prod_model,
        "rf_params": rf_params if prod_model == "rf" else None,
        "max_horizon": prep.MAX_H,
        "combine_rule": prep.COMBINE_RULE,
        "model_filename_pattern": f"{prod_model}_{{mode}}_h{{h:02d}}.joblib",
        "feature_columns": feature_cols,
        "climatology_path": "data/processed/climatology.csv",
        "params_path": "data/processed/params.json",
        "environment": {
            "python_version": sys.version.split()[0],
            "sklearn_version": sklearn.__version__,
            "joblib_version": joblib.__version__,
        },
    }
    (MODELS_DIR / "metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Hoàn tất xuất 114 mô hình + metadata.json sau {time.time() - t_start:.1f}s!")


# ==============================================================================
# 6. CHƯƠNG TRÌNH CHÍNH (CLI)
# ==============================================================================
def main() -> None:
    parser = argparse.ArgumentParser(description="TV3 - Huấn luyện và đánh giá mô hình hồi quy PM2.5")
    parser.add_argument("--skip-tune", action="store_true", help="Bỏ qua bước tune siêu tham số Random Forest")
    parser.add_argument("--export-prod", action="store_true", help="Train đủ 114 mốc (72 A + 42 B) và lưu models/")
    parser.add_argument(
        "--prod-model", type=str, default="rf", choices=["rf", "hgb", "lr"],
        help="Loại mô hình xuất ra models/ cho TV5 khi dùng --export-prod (mặc định: rf)",
    )
    args = parser.parse_args()

    if args.skip_tune:
        rf_params = dict(DEFAULT_RF_PARAMS)
        print("Dùng cấu hình Random Forest mặc định:", rf_params)
    else:
        rf_params, df_tune = tune_random_forest(horizon=24)
        FIG_DIR.mkdir(parents=True, exist_ok=True)
        df_tune.to_csv(FIG_DIR / "tv3_rf_tuning_val.csv", index=False)

    df_metrics, _, artifacts = run_evaluation(rf_params)
    plot_all_results(df_metrics, artifacts)
    print_markdown_summary(df_metrics)

    print("\nGợi ý kiểm tra liên thông ngay với TV4 (tính AQI & phân loại 5 mức):")
    print("  python src/aqi.py --eval data/processed/test_predictions.csv --models y_pred_lr y_pred_rf y_pred_hgb")

    if args.export_prod:
        export_production_models(args.prod_model, rf_params)


if __name__ == "__main__":
    main()
