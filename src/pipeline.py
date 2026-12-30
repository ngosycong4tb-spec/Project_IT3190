"""TV5: nối tiền xử lý, dự báo PM2.5 và phân loại AQI cho dữ liệu lịch sử Hà Nội."""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Mapping
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from . import aqi, preprocess


LOCATION = "Hoàn Kiếm, Hà Nội"
DEMO_TIME = "2026-10-15T08:00"
STANDARDS = ("2012", "2024")


class ForecastError(ValueError):
    """Lỗi đầu vào hoặc dữ liệu có thể hiển thị trực tiếp trên giao diện."""


class ForecastPipeline:
    def __init__(self, model_bundle: Path | None = None):
        self.clean, caps = preprocess.prepare()
        self.first = max(self.clean.index.min(), pd.Timestamp(preprocess.TEST_START))
        self.last = self.clean.index.max()
        self.seasonal = preprocess.climatology(self.clean).set_index(["month", "hour_local"])
        self.air = preprocess.load_air_quality()
        pm25_lo, pm25_hi = preprocess.VALID_RANGE["pm25"]
        raw_pm25 = pd.to_numeric(self.air["pm25"], errors="coerce")
        self.actual_pm25 = raw_pm25.where((raw_pm25 >= pm25_lo) & (raw_pm25 <= pm25_hi))
        self.models = None
        self.horizon_weights: dict[int, tuple[float, float]] = {}
        if model_bundle is not None:
            self.weather = preprocess.load_weather()
            self.forecasts = {
                "_d1": preprocess.forecast_for("B", 1),
                "_d2": preprocess.forecast_for("B", 19),
            }
            self.params = {
                "clip_caps": caps,
                "feature_columns": {mode: preprocess.load_dataset(mode, 1)[3] for mode in preprocess.MAX_H},
            }
            self.models, self.horizon_weights = self._load_models(model_bundle, self.params["feature_columns"])

    @staticmethod
    def _set_single_thread(model) -> None:
        if isinstance(model, RandomForestRegressor):
            model.n_jobs = 1
        for est in getattr(model, "estimators_", ()):
            if isinstance(est, RandomForestRegressor):
                est.n_jobs = 1

    @staticmethod
    def _load_models(path: Path, feature_columns: Mapping[str, list[str]]) -> tuple[Mapping, dict[int, tuple[float, float]]]:
        expected = [(mode, h) for mode, max_h in preprocess.MAX_H.items() for h in range(1, max_h + 1)]
        horizon_weights: dict[int, tuple[float, float]] = {}
        # Joblib chỉ dùng với tệp cục bộ từ nguồn tin cậy.
        if path.is_dir():
            models, horizon_weights = ForecastPipeline._load_model_directory(path, expected, feature_columns)
        else:
            models = joblib.load(path)
        if not isinstance(models, Mapping):
            raise ForecastError("Tệp mô hình cần chứa một mapping có khóa (cách, số giờ).")
        missing = [key for key in expected if not callable(getattr(models.get(key), "predict", None))]
        if missing:
            mode, hour = missing[0]
            raise ForecastError(f"Tệp mô hình thiếu {len(missing)} bộ dự báo hợp lệ, ví dụ {mode} +{hour} giờ.")
        for key in expected:
            ForecastPipeline._set_single_thread(models[key])
        return models, horizon_weights

    @staticmethod
    def _load_model_directory(path: Path, expected: list[tuple[str, int]],
                              feature_columns: Mapping[str, list[str]]) -> tuple[dict, dict[int, tuple[float, float]]]:
        try:
            info = json.loads((path / "metadata.json").read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeError) as exc:
            raise ForecastError("metadata.json của TV3 không hợp lệ.") from exc
        if not isinstance(info, dict):
            raise ForecastError("metadata.json của TV3 cần chứa cấu hình mô hình.")
        model_type = info.get("model_type")
        if model_type not in ("rf", "hgb", "lr", "ens"):
            raise ForecastError("Loại mô hình trong metadata.json phải là ens, rf, hgb hoặc lr.")
        if info.get("max_horizon") != preprocess.MAX_H:
            raise ForecastError("Bộ mô hình TV3 cần đủ 72 mốc cách A và 42 mốc cách B.")
        if info.get("feature_columns") != feature_columns:
            raise ForecastError("Danh sách hoặc thứ tự đặc trưng của TV3 không khớp dữ liệu TV2.")
        pattern = f"{model_type}_{{mode}}_h{{h:02d}}.joblib"
        if info.get("model_filename_pattern") != pattern:
            raise ForecastError("Quy tắc đặt tên tệp mô hình trong metadata.json chưa đúng định dạng TV3.")
        files = {(mode, h): path / pattern.format(mode=mode, h=h) for mode, h in expected}
        missing = [file.name for file in files.values() if not file.is_file()]
        if missing:
            raise ForecastError(f"Thư mục mô hình thiếu {len(missing)} tệp, ví dụ {missing[0]}.")
        models = {}
        for (mode, h), file in files.items():
            model = joblib.load(file)
            columns = getattr(model, "feature_names_in_", None)
            if columns is not None and list(columns) != feature_columns[mode]:
                raise ForecastError(f"Đặc trưng của mô hình {file.name} không khớp metadata.json.")
            models[(mode, h)] = model
        weights: dict[int, tuple[float, float]] = {}
        raw_weights = info.get("horizon_weights")
        if isinstance(raw_weights, dict):
            for k, pair in raw_weights.items():
                if isinstance(pair, list) and len(pair) == 2:
                    weights[int(k)] = (float(pair[0]), float(pair[1]))
        return models, weights

    def metadata(self) -> dict:
        start = self.first + preprocess.LOCAL_OFFSET
        end = self.last + preprocess.LOCAL_OFFSET
        sample = pd.Timestamp(DEMO_TIME)
        return {
            "location": LOCATION,
            "first": start.isoformat(timespec="minutes"),
            "last": end.isoformat(timespec="minutes"),
            "default": (sample if start <= sample <= end else end).isoformat(timespec="minutes"),
            "has_models": self.models is not None,
            "horizon_hours": preprocess.WEEK_H,
        }

    def _predict_method(self, anchor: pd.Timestamp, mode: str) -> dict[int, float]:
        history_start = anchor - pd.Timedelta(hours=192)
        air = self.air.loc[history_start:anchor]
        weather = self.weather.loc[history_start:anchor]
        forecast = self.forecasts if mode == "B" else None
        features = preprocess.features_for_latest(air, weather, self.params, mode, forecast)
        expected = list(range(1, preprocess.MAX_H[mode] + 1))
        if features["horizon"].tolist() != expected or not (features.index == anchor).all():
            raise ForecastError(f"Thiếu đặc trưng cho cách {mode} tại giờ đã chọn. Hãy chọn một mốc khác.")

        cols = self.params["feature_columns"][mode]
        values = {}
        for i, horizon in enumerate(expected):
            output = self.models[(mode, horizon)].predict(features.iloc[i : i + 1][cols])
            value = float(output[0])
            if not math.isfinite(value):
                raise ForecastError(f"Mô hình {mode} +{horizon} giờ trả về giá trị PM2.5 không hợp lệ.")
            values[horizon] = max(0.0, value)
        return values

    def _parse_local_time(self, time_local: str) -> tuple[pd.Timestamp, pd.Timestamp]:
        try:
            local = pd.Timestamp(time_local)
        except (ValueError, TypeError) as exc:
            raise ForecastError("Hãy chọn ngày và giờ hợp lệ theo giờ Hà Nội.") from exc
        if pd.isna(local) or local.tzinfo is not None or local != local.floor("h"):
            raise ForecastError("Hãy chọn một giờ tròn theo giờ Hà Nội (UTC+7).")
        anchor = local - preprocess.LOCAL_OFFSET
        if not self.first <= anchor <= self.last:
            raise ForecastError("Giờ đã chọn nằm ngoài khoảng dữ liệu có thể chạy lại.")
        return local, anchor

    def actuals(self, time_local: str) -> dict:
        """Tra cứu PM2.5 thực tế (Weatherbit) sau mốc t để đối chiếu backtest; KHÔNG dùng làm đầu vào dự báo."""
        local, anchor = self._parse_local_time(time_local)
        values: list[float | None] = []
        available = 0
        for h in range(1, preprocess.WEEK_H + 1):
            target_utc = anchor + pd.Timedelta(hours=h)
            val = self.actual_pm25.get(target_utc)
            if val is not None and pd.notna(val) and math.isfinite(float(val)):
                values.append(round(float(val), 2))
                available += 1
            else:
                values.append(None)
        return {
            "issued_at_local": local.isoformat(timespec="minutes"),
            "source": "Weatherbit (CAMS/SILAM)",
            "values": values,
            "available_count": available,
        }

    def forecast(self, time_local: str, mode: str = "demo", standard: str = "2012") -> dict:
        if mode not in ("demo", "model") or standard not in STANDARDS:
            raise ForecastError("Chế độ dự báo hoặc phiên bản EPA không hợp lệ.")
        local, anchor = self._parse_local_time(time_local)

        at_anchor = self.clean.at[anchor, "pm25"]
        if pd.isna(at_anchor):
            raise ForecastError("Thiếu PM2.5 ở giờ đã chọn. Hãy chọn một mốc khác.")
        if mode == "model":
            if self.models is None:
                raise ForecastError("Chế độ mô hình cần tệp mô hình của TV3.")
            try:
                values_a = self._predict_method(anchor, "A")
                values_b = self._predict_method(anchor, "B")
            except ValueError as exc:
                raise ForecastError(str(exc)) from exc

        rows = []
        for h in range(1, preprocess.WEEK_H + 1):
            target = local + pd.Timedelta(hours=h)
            if h > preprocess.MAX_H["A"]:
                pm25 = float(self.seasonal.at[(target.month, target.hour), "pm25_median"])
                source = "seasonal"
            elif mode == "demo":
                pm25 = float(at_anchor)
                source = "persistence"
            elif h <= preprocess.MAX_H["B"]:
                w_a, w_b = self.horizon_weights.get(h, (0.5, 0.5))
                pm25 = max(0.0, w_a * values_a[h] + w_b * values_b[h])
                source = "ensemble"
            else:
                pm25 = max(0.0, values_a[h])
                source = "A"

            converted = aqi.predict_pm25_to_output(pm25, pm25_standard=standard)
            rows.append({
                "horizon_h": h,
                "target_time_local": target.isoformat(timespec="minutes"),
                "pm25": converted["pm25"],
                "aqi": converted["aqi"],
                "level": converted["label"],
                "color": converted["color"],
                "source": source,
            })
        return {
            "issued_at_local": local.isoformat(timespec="minutes"),
            "location": LOCATION,
            "mode": mode,
            "standard": standard,
            "rows": rows,
        }


def main():
    parser = argparse.ArgumentParser(description="Dự báo PM2.5 theo giờ trên dữ liệu đã lưu.")
    parser.add_argument("--at", default=DEMO_TIME, help="Mốc Hà Nội, dạng 2026-10-15T08:00")
    parser.add_argument("--standard", default="2012", choices=STANDARDS)
    parser.add_argument("--models", type=Path, help="Thư mục mô hình TV3 hoặc một tệp .joblib gộp")
    parser.add_argument("--output", type=Path, default=Path("du_bao_tv5.csv"))
    args = parser.parse_args()
    try:
        pipe = ForecastPipeline(args.models)
        result = pipe.forecast(args.at, "model" if args.models else "demo", args.standard)
        data = pd.DataFrame(result["rows"]).assign(
            issued_at_local=result["issued_at_local"], mode=result["mode"], epa_standard=result["standard"]
        )
        data.to_csv(args.output, index=False, encoding="utf-8-sig")
    except (ForecastError, OSError) as exc:
        parser.exit(1, f"Lỗi: {exc}\n")
    print(f"Đã lưu {len(data)} giờ dự báo ({result['mode']}) vào {args.output}")


if __name__ == "__main__":
    main()
