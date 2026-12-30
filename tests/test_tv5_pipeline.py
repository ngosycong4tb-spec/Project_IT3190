import json
import tempfile
import unittest
from pathlib import Path

import joblib

from src import aqi, preprocess
from src.pipeline import DEMO_TIME, ForecastError, ForecastPipeline


class ConstantModel:
    def __init__(self, value):
        self.value = value

    def predict(self, features):
        assert len(features) == 1 and not features.isna().any().any()
        return [self.value]


class TestTV5Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipeline = ForecastPipeline()

    def test_demo_uses_data_at_selected_hour_and_returns_a_week(self):
        result = self.pipeline.forecast(DEMO_TIME)
        rows = result["rows"]
        self.assertEqual(result["mode"], "demo")
        self.assertEqual([row["horizon_h"] for row in rows], list(range(1, 169)))
        self.assertEqual(rows[0]["target_time_local"], "2026-10-15T09:00")
        self.assertEqual(rows[-1]["target_time_local"], "2026-10-22T08:00")
        anchor = self.pipeline.clean.loc[self.pipeline.clean["time_local"].astype(str) == "2026-10-15 08:00:00"]
        self.assertEqual(rows[0]["pm25"], round(float(anchor["pm25"].iloc[0]), 2))
        self.assertEqual(rows[71]["pm25"], rows[0]["pm25"])
        self.assertEqual(rows[71]["source"], "persistence")
        self.assertEqual(rows[72]["source"], "seasonal")
        self.assertEqual(rows[-1]["pm25"], self.pipeline.seasonal.at[(10, 8), "pm25_median"])

    def test_aqi_uses_selected_standard(self):
        for standard in ("2012", "2024"):
            prediction = self.pipeline.forecast(DEMO_TIME, standard=standard)["rows"][0]
            expected = aqi.predict_pm25_to_output(prediction["pm25"], standard)
            self.assertEqual(prediction["aqi"], expected["aqi"])
            self.assertEqual(prediction["level"], expected["label"])

    def test_bad_request_and_unavailable_models(self):
        for time in ("", "2020-07-15T10:00", "2026-10-15T08:30", "2026-10-15T08:00+07:00"):
            with self.subTest(time=time), self.assertRaises(ForecastError):
                self.pipeline.forecast(time)
        with self.assertRaisesRegex(ForecastError, "TV3"):
            self.pipeline.forecast(DEMO_TIME, mode="model")

    def test_model_bundle_and_horizon_boundaries(self):
        bundle = {
            (mode, h): ConstantModel(20 if mode == "A" else 60)
            for mode, max_hour in preprocess.MAX_H.items()
            for h in range(1, max_hour + 1)
        }
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "regression.joblib"
            joblib.dump(bundle, path)
            pipeline = ForecastPipeline(path)
            joblib.dump({("A", 1): ConstantModel(20)}, path)
            with self.assertRaisesRegex(ForecastError, "thiếu"):
                ForecastPipeline(path)
        rows = pipeline.forecast(DEMO_TIME, mode="model")["rows"]
        for index in (0, 17, 18, 41):
            self.assertEqual((rows[index]["pm25"], rows[index]["source"]), (40, "ensemble"))
        for index in (42, 71):
            self.assertEqual((rows[index]["pm25"], rows[index]["source"]), (20, "A"))
        self.assertEqual(rows[72]["source"], "seasonal")

    def test_loads_tv3_model_directory_and_checks_feature_order(self):
        columns = {mode: preprocess.load_dataset(mode, 1)[3] for mode in preprocess.MAX_H}
        metadata = {
            "model_type": "rf",
            "max_horizon": preprocess.MAX_H,
            "feature_columns": columns,
            "model_filename_pattern": "rf_{mode}_h{h:02d}.joblib",
        }
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            metadata_path = directory / "metadata.json"
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            for mode, max_hour in preprocess.MAX_H.items():
                for h in range(1, max_hour + 1):
                    joblib.dump(ConstantModel(10 if mode == "A" else 30), directory / f"rf_{mode}_h{h:02d}.joblib")

            rows = ForecastPipeline(directory).forecast(DEMO_TIME, mode="model")["rows"]
            self.assertEqual((rows[0]["pm25"], rows[42]["pm25"]), (20, 10))
            self.assertEqual(len(rows), 168)

            metadata["feature_columns"]["B"] = list(reversed(columns["B"]))
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            with self.assertRaisesRegex(ForecastError, "thứ tự đặc trưng"):
                ForecastPipeline(directory)

            metadata["feature_columns"]["B"].reverse()
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            (directory / "rf_B_h42.joblib").unlink()
            with self.assertRaisesRegex(ForecastError, "rf_B_h42.joblib"):
                ForecastPipeline(directory)

    def test_missing_forecast_rejected_in_model_mode(self):
        bundle = {
            (mode, h): ConstantModel(20)
            for mode, max_hour in preprocess.MAX_H.items()
            for h in range(1, max_hour + 1)
        }
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "regression.joblib"
            joblib.dump(bundle, path)
            pipeline = ForecastPipeline(path)
        pipeline.forecasts["_d2"] = pipeline.forecasts["_d2"].iloc[:0]
        with self.assertRaisesRegex(ForecastError, "cách B"):
            pipeline.forecast(DEMO_TIME, mode="model")

    def test_actuals_matches_weatherbit_and_handles_tail_gracefully(self):
        forecast_rows = self.pipeline.forecast(DEMO_TIME)["rows"]
        self.assertNotIn("actual_pm25", forecast_rows[0])

        actuals = self.pipeline.actuals(DEMO_TIME)
        self.assertEqual(len(actuals["values"]), 168)
        self.assertEqual(actuals["available_count"], 168)
        target_first = self.pipeline.air.loc[self.pipeline.air["datetime_local"] == "2026-10-15 09:00:00", "pm25"].iloc[0]
        self.assertEqual(actuals["values"][0], round(float(target_first), 2))

        tail_actuals = self.pipeline.actuals("2026-12-02T00:00")
        self.assertEqual(len(tail_actuals["values"]), 168)
        self.assertEqual(tail_actuals["available_count"], 144)
        self.assertIsNotNone(tail_actuals["values"][143])
        self.assertIsNone(tail_actuals["values"][144])


if __name__ == "__main__":
    unittest.main()
