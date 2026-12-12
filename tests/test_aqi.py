"""
Kiểm thử tự động cho module src/aqi.py (TV4).
Cách chạy từ thư mục gốc repo:
    python -m unittest discover -s tests -v
"""

import math
import unittest

import numpy as np

from src.aqi import (
    calculate_composite_aqi,
    classify_aqi,
    compute_nowcast_pm25,
    evaluate_classification,
    pm25_to_aqi,
    predict_pm25_to_output,
)


class TestAQIModule(unittest.TestCase):
    def test_pm25_breakpoints_epa_2012(self):
        cases = [
            (0.0, 0),
            (12.0, 50),
            (12.1, 51),
            (35.4, 100),
            (35.5, 101),
            (55.4, 150),
            (55.5, 151),
            (150.4, 200),
            (150.5, 201),
            (250.4, 300),
            (500.4, 500),
        ]
        for pm25, expected in cases:
            with self.subTest(pm25=pm25):
                self.assertEqual(pm25_to_aqi(pm25, pm25_standard="2012"), expected)

    def test_pm25_breakpoints_epa_2024(self):
        self.assertEqual(pm25_to_aqi(9.0, pm25_standard="2024"), 50)
        self.assertEqual(pm25_to_aqi(9.1, pm25_standard="2024"), 51)
        self.assertEqual(pm25_to_aqi(125.4, pm25_standard="2024"), 200)
        self.assertEqual(pm25_to_aqi(325.4, pm25_standard="2024"), 500)

    def test_edge_cases_from_regression(self):
        # Số âm từ Hồi quy tuyến tính phải chặn về 0
        self.assertEqual(pm25_to_aqi(-12.5), 0)
        # Giá trị vượt trần bảng EPA chặn ở 500
        self.assertEqual(pm25_to_aqi(800.0), 500)
        # Thiếu dữ liệu trả về NaN
        self.assertTrue(math.isnan(pm25_to_aqi(None)))
        self.assertTrue(math.isnan(pm25_to_aqi(np.nan)))

    def test_classify_5_levels_and_ui_output(self):
        self.assertEqual(classify_aqi(30)["label"], "Tốt")
        self.assertEqual(classify_aqi(80)["label"], "Trung bình")
        self.assertEqual(classify_aqi(125)["label"], "Kém")
        self.assertEqual(classify_aqi(175)["label"], "Xấu")
        self.assertEqual(classify_aqi(250)["label"], "Rất xấu")
        self.assertEqual(classify_aqi(480)["label"], "Rất xấu")
        self.assertEqual(classify_aqi(np.nan)["level_id"], -1)

        out = predict_pm25_to_output(45.0)
        self.assertIn("aqi", out)
        self.assertIn("color", out)
        self.assertIn("advice", out)
        self.assertEqual(out["label"], "Kém")

    def test_composite_aqi_takes_maximum(self):
        # PM2.5 thấp nhưng PM10 rất cao -> AQI tổng hợp phải lấy theo PM10
        res = calculate_composite_aqi(pm25=5.0, pm10=300.0, pm25_standard="2012")
        self.assertEqual(res["dominant_pollutant"], "pm10")
        self.assertGreater(res["aqi"], 150)

    def test_nowcast_12h_rules(self):
        # 12 giờ không đổi = 50.0 -> NowCast = 50.0
        self.assertEqual(compute_nowcast_pm25([50.0] * 12), 50.0)
        # Thiếu 1 trong 3 giờ gần nhất vẫn hợp lệ
        self.assertFalse(math.isnan(compute_nowcast_pm25([40.0] * 10 + [np.nan, 42.0])))
        # Thiếu 2 trong 3 giờ gần nhất -> NaN theo chuẩn EPA
        self.assertTrue(math.isnan(compute_nowcast_pm25([40.0] * 9 + [np.nan, np.nan, 42.0])))

    def test_evaluate_classification_perfect(self):
        y = [5.0, 20.0, 45.0, 100.0, 200.0]
        res = evaluate_classification(y, y, pm25_standard="2012")
        self.assertEqual(res["accuracy"], 1.0)
        self.assertEqual(res["macro_f1"], 1.0)
        self.assertEqual(res["n_samples"], 5)


if __name__ == "__main__":
    unittest.main()