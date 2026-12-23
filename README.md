# Dự báo nồng độ PM2.5 theo giờ tại Hà Nội, tính AQI và phân loại mức ô nhiễm

> **Đồ án môn Học máy và Khai phá dữ liệu (IT3190) — Nhóm 19**  
> Trường Công nghệ Thông tin và Truyền thông, Đại học Bách khoa Hà Nội

---

## 1. Giới thiệu đề tài

Hà Nội thường xuyên đối mặt với tình trạng ô nhiễm bụi mịn **PM2.5** nghiêm trọng, đặc biệt vào các tháng mùa đông. Đồ án xây dựng một hệ thống hoàn chỉnh từ thu thập dữ liệu, tiền xử lý chống rò rỉ, huấn luyện mô hình học máy dự báo nồng độ **PM2.5 theo giờ trong 7 ngày tới (168 giờ)** tại khu vực trung tâm Hà Nội (Hoàn Kiếm, `21.0285°N, 105.8542°E`), quy đổi sang chỉ số chất lượng không khí **AQI (chuẩn US EPA 2012 & 2024)**, phân loại thành **5 mức cảnh báo sức khỏe** (*Tốt, Trung bình, Kém, Xấu, Rất xấu*) và hiển thị trực quan trên giao diện web.

### Điểm nổi bật của hệ thống
- **Chống rò rỉ dữ liệu chặt chẽ:** Mọi đặc trưng chỉ sử dụng thông tin khả dụng tại thời điểm dự báo $t$, chia tập theo thứ tự thời gian có vùng đệm ranh giới và kiểm chứng bằng **9 ca kiểm thử tự động** (`tests/test_leakage.py`).
- **Kết hợp dữ liệu quan sát & dự báo thời tiết quá khứ:** So sánh và kết hợp **Cách A** (53 đặc trưng quan sát đến $t$) và **Cách B** (62 đặc trưng, bổ sung dự báo thời tiết Open-Meteo phát ra trước $t$ ít nhất 6 giờ).
- **Chiến lược dự báo 7 ngày (168 giờ):**
  - **`+1` đến `+42` giờ:** Trung bình **50/50** giữa Cách A và Cách B (dự báo trực tiếp theo từng mốc giờ).
  - **`+43` đến `+72` giờ:** Dự báo bằng **Cách A** (tổng cộng $72 + 42 = 114$ mô hình Random Forest).
  - **`+73` đến `+168` giờ (ngày 4–7):** Tra mức trung vị lịch sử theo `(tháng, giờ Hà Nội)` (**Climatology**).
- **Quy đổi AQI chuẩn US EPA & giao diện trực quan:** Hỗ trợ cả EPA 2012, EPA 2024 và NowCast 12 giờ; giao diện web hiển thị biểu đồ 168 giờ, bảng chi tiết từng giờ kèm mã màu và nút xuất CSV.

---

## 2. Dữ liệu và Kết quả chính

### Bộ dữ liệu
| Nguồn dữ liệu | Phạm vi thời gian (giờ Hà Nội) | Quy mô | Vai trò |
|---|---|---|---|
| **Weatherbit API** (Chất lượng không khí) | 13/01/2022 00:00 – 08/12/2026 00:00 | 42 961 giờ | PM2.5 (biến mục tiêu), PM10, O₃, NO₂, SO₂, CO, AQI tham chiếu |
| **Weatherbit API** (Thời tiết quan sát) | 13/01/2022 07:00 – 08/12/2026 06:00 | 42 960 giờ | Nhiệt độ, độ ẩm, điểm sương, áp suất, gió, mưa, mây, bức xạ… |
| **Open-Meteo Previous Runs API** | 20/01/2024 19:00 – 09/12/2026 06:00 | 25 284 giờ | Dự báo thời tiết phát trước ~1 ngày (`_d1`) và ~2 ngày (`_d2`) cho Cách B |

> **Lưu ý về bản chất dữ liệu:** Số liệu chất lượng không khí từ Weatherbit là **số liệu mô hình** (tổng hợp từ CAMS/SILAM và đồng hóa dữ liệu), không phải số đo trực tiếp từ trạm quan trắc mặt đất. Sau khi ghép bảng theo khóa UTC (`ts`) và loại bỏ 144 bản ghi tạm thời (`interim`) ở cuối bảng thời tiết, bảng sạch gồm **42 816 giờ** liên tục (`13/01/2022 07:00` – `02/12/2026 06:00`).

### Kết quả mô hình chính (Random Forest) trên tập kiểm tra trọn 1 năm (`01/12/2025 – 01/12/2026`)

| Chân trời | Chế độ | MAE (µg/m³) | RMSE (µg/m³) | $R^2$ | Accuracy (5 mức) | Đúng hoặc lệch $\le 1$ mức |
|---|---|---:|---:|---:|---:|---:|
| **+1 giờ** | A+B (50/50) | **8,86** | **15,04** | **0,797** | **75,82%** | **98,95%** |
| **+6 giờ** | A+B (50/50) | 14,38 | 21,57 | 0,582 | 59,54% | — |
| **+24 giờ** | A+B (50/50) | **16,62** | **24,52** | **0,458** | **53,17%** | **95,02%** |
| **+42 giờ** | A+B (50/50) | 18,19 | 26,51 | 0,367 | 48,98% | — |
| **+72 giờ** | Chỉ A | **19,95** | **28,67** | **0,260** | **45,45%** | **90,90%** |
| **+168 giờ** | Climatology | 21,18 | 31,75 | 0,074 | 44,24% | 88,92% |

- Trên dữ liệu lịch sử 6 chất ô nhiễm tại Hà Nội, **PM2.5 là chất chi phối AQI trong 92,93% thời gian**.
- Mô hình Random Forest vượt **Hồi quy tuyến tính (baseline)** về MAE ở mọi chân trời, vượt xa **Persistence** và **Climatology**, đồng thời ổn định hơn **HistGradientBoosting** ở tầm xa (`+42` đến `+72` giờ).

---

## 3. Cài đặt và Hướng dẫn chạy

**Yêu cầu:** Python $\ge 3.10$. Chạy tất cả các lệnh từ thư mục gốc của dự án.

### Cài đặt thư viện
```bash
pip install -r requirements.txt
```

### Khởi chạy nhanh giao diện web dự báo 7 ngày
```bash
python -m src.app
```
- Lần chạy đầu tiên (khi chưa có đủ 114 tệp mô hình trong `models/`), hệ thống sẽ **tự động huấn luyện và lưu toàn bộ 114 mô hình Random Forest** (~3–6 phút tùy CPU) rồi tự mở máy chủ web. Từ các lần sau, web nạp thẳng mô hình trong vài giây.
- Mở trình duyệt tại: **http://127.0.0.1:8765**
- Tùy chọn nâng cao:
  ```bash
  python -m src.app --port 8766        # Đổi cổng nếu 8765 đang bận
  python -m src.app --retrain          # Ép huấn luyện lại 114 mô hình
  python -m src.app --model-type hgb   # Tự huấn luyện bằng HistGradientBoosting
  ```

### Chạy từng mô-đun & kiểm thử độc lập
```bash
# 1. Tiền xử lý dữ liệu và kiểm thử chống rò rỉ
python src/preprocess.py
python tests/test_leakage.py

# 2. Huấn luyện, đánh giá đầy đủ 5 mô hình hồi quy (1h–168h) và vẽ biểu đồ
python src/train_regression.py --export-prod --prod-model rf

# 3. Kiểm chứng AQI (EPA 2012/2024, NowCast) và đánh giá phân loại 5 mức
python src/aqi.py --eval data/processed/test_predictions.csv

# 4. Xuất dự báo 168 giờ ra tệp CSV bằng dòng lệnh
python -m src.pipeline --models models --at 2026-10-15T08:00 --output du_bao_tv5.csv

# 5. Chạy toàn bộ kiểm thử tự động (AQI + Pipeline tích hợp)
python -m unittest discover -s tests -v
```

### Cấu hình API Key (chỉ cần khi thu thập lại dữ liệu mới)
Chạy dự báo và đánh giá trên bộ dữ liệu đã lưu **không cần API key**. Nếu muốn tải lại dữ liệu từ Weatherbit:
1. Sao chép `.env.example` thành `.env`.
2. Điền khóa API cá nhân vào dòng `WEATHERBIT_KEY=<api_key_cua_ban>`.
3. Chạy `python src/collect_data.py` và `python src/check_data.py` *(tuyệt đối không đưa file `.env` lên Git hoặc file nộp bài)*.

---

## 4. Cấu trúc dự án

```text
Project_IT3190/
├── data/                       # Dữ liệu thô và đã gộp từ Weatherbit & Open-Meteo
│   ├── airquality_hanoi.csv    # Chất lượng không khí theo giờ (42 961 bản ghi)
│   ├── weather_hanoi.csv       # Thời tiết quan sát theo giờ (42 960 bản ghi)
│   ├── forecast_hanoi.csv      # Dự báo thời tiết quá khứ Open-Meteo (25 284 bản ghi)
│   └── processed/              # Dữ liệu sạch sinh tự động (không đưa lên Git)
├── notebooks/
│   └── eda_pm25.ipynb          # Phân tích dữ liệu khám phá (EDA, ACF/PACF)
├── src/
│   ├── collect_data.py         # Thu thập dữ liệu lịch sử từ Weatherbit API
│   ├── check_data.py           # Gộp file, kiểm tra múi giờ và chất lượng dữ liệu
│   ├── collect_forecast.py     # Thu thập dự báo thời tiết quá khứ (Open-Meteo)
│   ├── check_forecast.py       # Gộp và đối chiếu độ chính xác dự báo thời tiết
│   ├── preprocess.py           # Làm sạch, tạo 53/62 đặc trưng, chia tập, kiểm tra rò rỉ
│   ├── train_regression.py     # Huấn luyện, tinh chỉnh, đánh giá và xuất 114 mô hình hồi quy
│   ├── aqi.py                  # Quy đổi AQI (US EPA 2012/2024, NowCast) và phân loại 5 mức
│   ├── pipeline.py             # Pipeline dự báo 7 ngày (168 giờ) dùng chung cho CLI & Web
│   ├── app.py                  # Máy chủ web cục bộ (tự động huấn luyện/nạp mô hình)
│   └── tv5_web/                # Giao diện web (HTML, CSS, JavaScript)
├── tests/
│   ├── test_leakage.py         # 9 ca kiểm thử tự động chống rò rỉ dữ liệu
│   ├── test_aqi.py             # 7 ca kiểm thử quy đổi AQI, NowCast và phân loại
│   └── test_tv5_pipeline.py    # 6 ca kiểm thử tích hợp pipeline và giao diện
├── bao_cao/                    # Nội dung báo cáo Markdown và biểu đồ kết quả
├── models/                     # Thư mục lưu 114 mô hình .joblib (tự sinh khi chạy)
├── requirements.txt            # Danh sách thư viện Python
├── .env.example                # Mẫu cấu hình API key
├── readme.txt                  # Bản tóm tắt văn bản thuần kèm hồ sơ nộp bài
└── README.md                   # Tài liệu giới thiệu dự án (file này)
```

---

## 5. Nhóm thực hiện (Nhóm 19)

| STT | Họ và tên | MSSV | Vai trò & Mảng phụ trách |
|---:|---|---|---|
| 1 | **Bùi Quang Minh** | `202416289` | TV1 — Thu thập dữ liệu Weatherbit & Open-Meteo, kiểm tra múi giờ |
| 2 | **Ngô Sỹ Công** | `202416145` | TV2 — Tiền xử lý, tạo 53/62 đặc trưng, kiểm thử chống rò rỉ dữ liệu |
| 3 | **Ngô Đức Anh Thái** | `202416348` | TV3 — Phân tích khám phá (EDA), huấn luyện & đánh giá mô hình hồi quy |
| 4 | **Nguyễn Đức Quang** | `202416327` | TV4 — Quy đổi AQI chuẩn US EPA (2012/2024, NowCast), phân loại 5 mức |
| 5 | **Dương Đình Nguyên** | `202416306` | TV5 — Tích hợp pipeline dự báo 7 ngày, giao diện web & kiểm thử hệ thống |

---

## 6. Nguồn dữ liệu và Thư viện tham khảo

- **Dữ liệu chất lượng không khí & thời tiết quan sát:** Weatherbit API v2.0 (`https://www.weatherbit.io/api`), tổng hợp từ các mô hình khí quyển CAMS/SILAM.
- **Dữ liệu dự báo thời tiết quá khứ (Cách B):** **Weather data by Open-Meteo.com** (`https://open-meteo.com/en/docs/previous-runs-api`, giấy phép CC BY 4.0).
- **Quy chuẩn AQI:** U.S. Environmental Protection Agency (*Technical Assistance Document for the Reporting of Daily Air Quality — AQI*, 2012 & 2024; thuật toán NowCast).
- **Thư viện Python:** `pandas`, `numpy`, `scikit-learn`, `statsmodels`, `matplotlib`, `seaborn`, `joblib`, `requests`, `python-dotenv`.
