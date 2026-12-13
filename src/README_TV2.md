# TV2 – Tiền xử lý và đặc trưng

## Phương án nhóm chốt: dự báo PM2.5 cho 7 ngày tới
| Khoảng dự báo | Cách dự báo | Lý do |
|---|---|---|
| 1 – 42 giờ, từng giờ | Trung bình 50/50 của mô hình A và mô hình B | Kết hợp tốt nhất ở mọi mốc trong khoảng này |
| 43 – 72 giờ, từng giờ | Chỉ mô hình A | Không còn bản dự báo thời tiết phát đủ sớm cho B |
| Ngày 4 – 7 | Mức thường gặp theo mùa (`climatology.csv`) | Xa hơn khoảng 3 ngày, mô hình không còn hơn trung bình nhiều năm |

**Mỗi mốc h có một mô hình riêng**: 72 mô hình A và 42 mô hình B. Nhóm đã thử dùng một mô hình chung cho mọi h (thêm cột `horizon`), kết quả kém hơn rõ ở các mốc gần: h = 1 cho MAE 11,4, so với 8,9 khi dùng mô hình riêng.

## Chạy
Chạy từ thư mục gốc repo. Cần có sẵn các file `data/*.csv` của TV1.
```
python src/preprocess.py                          # khoảng 5 giây, sinh file + kiểm tra rò rỉ
python src/preprocess.py --export A_1 A_24 B_24   # xuất thêm CSV vài mốc để xem bằng Excel
python tests/test_leakage.py                      # 9 bài kiểm thử, phải DAT hết
```

## Đầu ra (`data/processed/`, không commit)
| File | Ai dùng | Nội dung |
|---|---|---|
| `hourly_clean.csv` | TV3 (EDA), TV4 | Bảng theo giờ đã ghép, làm sạch, có `time_local`, `wb_aqi`, `pm25_spike_flag` |
| `climatology.csv` | TV5, TV3 | PM2.5 trung vị, p25, p75 và trung bình theo (tháng, giờ Hà Nội), chỉ tính trên train |
| `params.json` | TV5 | Ngưỡng cắt, danh sách cột đặc trưng của A và B, quy tắc kết hợp |
| `preprocess_report.json` | TV2 | Số liệu cho báo cáo, kết quả kiểm tra rò rỉ |

Dữ liệu train/val/test của từng mốc h **không ghi ra file**, vì 114 mốc sẽ nặng khoảng 700 MB. Thay vào đó, lấy trực tiếp trong code, mỗi mốc chưa tới 1 giây:

```python
import sys; sys.path.insert(0, "src")
from preprocess import load_dataset, MAX_H
from sklearn.ensemble import HistGradientBoostingRegressor

models = {}
for mode in ("A", "B"):
    for h in range(1, MAX_H[mode] + 1):
        tr, va, te, cols = load_dataset(mode, h)
        models[(mode, h)] = HistGradientBoostingRegressor(max_iter=400, learning_rate=0.05,
                                                          random_state=0).fit(tr[cols], tr["y_pm25"])
```
Train cả 114 mô hình mất khoảng 3–4 phút. Mỗi mô hình Gradient Boosting chỉ nặng khoảng 1 MB.

## Chia tập (chung cho A và B)
- **Train**: đến hết 31/05/2025. Cách A bắt đầu từ 01/2022, Cách B từ 20/01/2024.
- **Val**: 01/06/2025 – 30/11/2025.
- **Test**: 01/12/2025 – 01/12/2026.

Các mốc trên tính theo giờ UTC. Ở cùng một h, tập test của A và B giống hệt nhau, nên kết hợp và so sánh trực tiếp được.

## Kết quả thử nghiệm (MAE trên test, µg/m³; Gradient Boosting, chưa tinh chỉnh)
| h (giờ) | Giữ nguyên | Trung bình theo mùa | A | B | **Phương án chốt** |
|---|---|---|---|---|---|
| 1 | 9,31 | 21,38 | 8,94 | 9,09 | **8,85** |
| 6 | 17,11 | 21,37 | 14,52 | 14,62 | **14,11** |
| 24 | 20,23 | 21,34 | 17,10 | 16,96 | **16,42** |
| 42 | 25,18 | 21,34 | 19,41 | 18,77 | **18,44** |
| 72 | 26,04 | 21,35 | 20,58 | – | **20,58** |
| 168 | 27,89 | **21,18** | – | – | 21,18 |

## Quy ước cho TV3 / TV4 / TV5
- Không dùng `wb_aqi`, `time_local`, `target_time_utc` làm đặc trưng. Hàm `load_dataset` đã tự loại các cột này khỏi `cols`.
- Hồi quy tuyến tính: dùng `make_pipeline(StandardScaler(), LinearRegression())`, chỉ fit trên train.
- Không trộn ngẫu nhiên. Nếu cần cross-validation, dùng `TimeSeriesSplit`.
- TV5: `features_for_latest(aq_df, wx_df, params, "A")` trả về 72 dòng (h = 1..72) tại giờ mới nhất. Dòng thứ h đưa vào mô hình `(A, h)`. Cách B làm tương tự với `"B"` và bảng dự báo thời tiết. Ngày 4–7 tra `climatology.csv` theo tháng và giờ.
