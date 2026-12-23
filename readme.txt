================================================================================
  ĐỒ ÁN MÔN HỌC MÁY VÀ KHAI PHÁ DỮ LIỆU (IT3190) — NHÓM 19
  Trường Công nghệ Thông tin và Truyền thông — Đại học Bách khoa Hà Nội
  Đề tài: Dự báo nồng độ PM2.5 theo giờ tại Hà Nội, tính chỉ số AQI và
          phân loại 5 mức ô nhiễm (Tốt, Trung bình, Kém, Xấu, Rất xấu)
================================================================================

1. GIỚI THIỆU ĐỀ TÀI
--------------------------------------------------------------------------------
Hệ thống dự báo nồng độ bụi mịn PM2.5 theo từng giờ trong 7 ngày tới (168 giờ)
tại khu vực trung tâm Hà Nội (Hoàn Kiếm: lat=21.0285, lon=105.8542), sau đó quy
đổi sang chỉ số AQI theo chuẩn US EPA (2012 & 2024), phân loại thành 5 mức cảnh
báo sức khỏe và hiển thị trực quan qua giao diện web.

Phương án dự báo 7 ngày (chiến lược Direct Multi-Horizon, chống rò rỉ dữ liệu):
  - Từ +1 đến +42 giờ : Trung bình 50/50 giữa Cách A (53 đặc trưng quan sát)
                        và Cách B (62 đặc trưng, thêm dự báo thời tiết
                        Open-Meteo phát trước thời điểm dự báo ít nhất 6 giờ).
  - Từ +43 đến +72 giờ: Chỉ dùng Cách A (tổng cộng 72 + 42 = 114 mô hình RF).
  - Ngày 4–7 (73–168h): Trung vị lịch sử theo (tháng, giờ Hà Nội) (Climatology).

Kết quả mô hình chính (Random Forest) trên tập kiểm tra 01/12/2025 – 01/12/2026:
  - +1 giờ  : MAE =  8,86 ug/m3 | RMSE = 15,04 | R2 = 0,797 | Acc = 75,82%
  - +24 giờ : MAE = 16,62 ug/m3 | RMSE = 24,52 | R2 = 0,458 | Acc = 53,17%
  - +72 giờ : MAE = 19,95 ug/m3 | RMSE = 28,67 | R2 = 0,260 | Acc = 45,45%
  - PM2.5 là chất ô nhiễm chi phối AQI trong 92,93% thời gian tại Hà Nội.

Lưu ý bản chất dữ liệu: Số liệu chất lượng không khí từ Weatherbit là số liệu
mô hình (tổng hợp từ CAMS/SILAM), không phải số đo trực tiếp từ trạm quan trắc.

2. THÀNH VIÊN NHÓM 19
--------------------------------------------------------------------------------
  1. Bùi Quang Minh    (202416289) - Thu thập dữ liệu Weatherbit & Open-Meteo
  2. Ngô Sỹ Công       (202416145) - Tiền xử lý, đặc trưng & kiểm thử rò rỉ
  3. Ngô Đức Anh Thái  (202416348) - EDA & mô hình hồi quy dự báo PM2.5
  4. Nguyễn Đức Quang  (202416327) - Quy đổi AQI chuẩn US EPA & phân loại 5 mức
  5. Dương Đình Nguyên (202416306) - Tích hợp pipeline 7 ngày & giao diện web

3. CẤU TRÚC THƯ MỤC
--------------------------------------------------------------------------------
Project_IT3190/
 |-- README.md / readme.txt    Giới thiệu dự án và hướng dẫn chạy
 |-- requirements.txt          Thư viện Python cần cài
 |-- .env.example              Mẫu cấu hình API key (không nộp file .env thật)
 |-- data/
 |    |-- airquality_hanoi.csv Chất lượng không khí theo giờ (42 961 bản ghi)
 |    |-- weather_hanoi.csv    Thời tiết quan sát theo giờ (42 960 bản ghi)
 |    |-- forecast_hanoi.csv   Dự báo thời tiết quá khứ Open-Meteo (25 284 giờ)
 |    |-- raw/                 Dữ liệu thô tải từ API theo tháng/năm
 |    |-- processed/           Dữ liệu sạch tự sinh khi chạy preprocess.py
 |-- notebooks/
 |    |-- eda_pm25.ipynb       Phân tích dữ liệu khám phá (EDA, ACF/PACF)
 |-- src/
 |    |-- collect_data.py      Tải dữ liệu lịch sử từ Weatherbit API
 |    |-- check_data.py        Gộp file, kiểm tra múi giờ / giờ thiếu / NaN
 |    |-- collect_forecast.py  Tải dự báo thời tiết quá khứ từ Open-Meteo
 |    |-- check_forecast.py    Gộp và đối chiếu sai số dự báo thời tiết
 |    |-- preprocess.py        Làm sạch, tạo 53/62 đặc trưng, chia tập, kiểm tra rò rỉ
 |    |-- train_regression.py  Huấn luyện, tinh chỉnh, đánh giá và xuất 114 mô hình
 |    |-- aqi.py               Tính AQI (US EPA 2012/2024, NowCast) & phân loại 5 mức
 |    |-- pipeline.py          Pipeline dự báo 168 giờ dùng chung cho CLI và Web
 |    |-- app.py               Máy chủ web cục bộ (tự động train nếu thiếu models/)
 |    |-- tv5_web/             Giao diện web (HTML, CSS, JavaScript)
 |-- tests/
 |    |-- test_leakage.py      9 ca kiểm thử chống rò rỉ dữ liệu
 |    |-- test_aqi.py          7 ca kiểm thử AQI, NowCast và phân loại
 |    |-- test_tv5_pipeline.py 6 ca kiểm thử pipeline tích hợp
 |-- bao_cao/                  Nội dung báo cáo và các biểu đồ kết quả
 |-- models/                   Thư mục chứa 114 mô hình .joblib (tự sinh khi chạy)

4. CÀI ĐẶT VÀ CHẠY HỆ THỐNG
--------------------------------------------------------------------------------
Yêu cầu Python >= 3.10. Mở terminal tại thư mục gốc chứa requirements.txt:

  (1) Cài thư viện:
      pip install -r requirements.txt

  (2) Chạy giao diện web dự báo 7 ngày:
      python -m src.app
      -> Mở trình duyệt tại http://127.0.0.1:8765
      (Lần đầu chạy khi chưa có thư mục models/, hệ thống tự động huấn luyện đủ
       114 mô hình Random Forest rồi mở web; các lần sau nạp thẳng trong vài giây.)

  (3) Chạy riêng từng bước đánh giá và kiểm thử (tùy chọn):
      python src/preprocess.py
      python tests/test_leakage.py
      python src/train_regression.py --export-prod --prod-model rf
      python src/aqi.py --eval data/processed/test_predictions.csv
      python -m src.pipeline --models models --at 2026-10-15T08:00 --output du_bao.csv
      python -m unittest discover -s tests -v

5. CẤU HÌNH API KEY VÀ BẢO MẬT
--------------------------------------------------------------------------------
Chạy hệ thống trên dữ liệu đã lưu KHÔNG cần API key.
Chỉ khi cần thu thập lại dữ liệu từ Weatherbit:
  (1) Sao chép .env.example thành .env.
  (2) Điền: WEATHERBIT_KEY=<api_key_cua_ban>
  (3) Chạy: python src/collect_data.py ; python src/check_data.py
Tuyệt đối không đưa file .env hay API key vào mã nguồn, Git hoặc file nộp bài.

6. NGUỒN DỮ LIỆU VÀ THƯ VIỆN SỬ DỤNG
--------------------------------------------------------------------------------
- Weatherbit API v2.0 (https://www.weatherbit.io/api) — dữ liệu mô hình CAMS/SILAM.
- Weather data by Open-Meteo.com (giấy phép CC BY 4.0) — dự báo thời tiết Cách B.
- Chuẩn AQI US EPA 2012 & 2024 và thuật toán NowCast 12 giờ.
- Thư viện Python: pandas, numpy, scikit-learn, statsmodels, matplotlib,
  seaborn, joblib, requests, python-dotenv.
================================================================================
