# Chương 1. Giới thiệu bài toán

## 1.1. Bối cảnh

Hà Nội nhiều năm liền nằm trong nhóm các thành phố có mức ô nhiễm bụi mịn cao ở Đông Nam Á, nhất là vào các tháng mùa đông. Bụi mịn PM2.5 (hạt có đường kính khí động học ≤ 2,5 µm) đi sâu vào phế nang và máu, gây bệnh hô hấp, tim mạch. Chỉ số chất lượng không khí (AQI) là cách phổ biến để báo cho người dân mức độ ảnh hưởng tới sức khỏe. Nếu dự báo được nồng độ PM2.5 trong vài giờ tới, người dân có thể chủ động hạn chế ra ngoài, đeo khẩu trang hoặc đóng cửa sổ, còn cơ quan quản lý có thêm cơ sở để đưa ra cảnh báo.

## 1.2. Phát biểu bài toán

- **Đầu vào:** chuỗi số liệu theo giờ tại Hà Nội, gồm nồng độ các chất ô nhiễm (PM2.5, PM10, O₃, NO₂, SO₂, CO) và các biến thời tiết (nhiệt độ, độ ẩm, áp suất, gió, mưa, mây, bức xạ…) **tính đến thời điểm dự báo t**.
- **Đầu ra 1 (hồi quy):** nồng độ PM2.5 (µg/m³) dự đoán tại giờ t + h.
- **Đầu ra 2 (phân loại):** từ PM2.5 dự đoán, tính AQI theo bảng breakpoint của US EPA và xếp vào 5 mức: *Tốt, Trung bình, Kém, Xấu, Rất xấu*.
- **Ràng buộc:** mô hình chỉ được dùng thông tin có tại thời điểm dự báo, không dùng số liệu tương lai (tránh rò rỉ dữ liệu).

## 1.3. Hướng tiếp cận

1. Thu thập dữ liệu lịch sử theo giờ qua Weatherbit API (Chương 2).
2. Tiền xử lý, ghép bảng theo giờ, tạo đặc trưng trễ và trung bình trượt.
3. Hồi quy PM2.5: hồi quy tuyến tính làm baseline, rừng ngẫu nhiên làm mô hình chính; đánh giá bằng MAE, RMSE, R².
4. Tính AQI và phân loại 5 mức; đánh giá bằng accuracy, F1, ma trận nhầm lẫn.
5. Ghép thành một pipeline có giao diện để nhập ngày/vị trí và xem kết quả.

## 1.4. Phạm vi

- Một vị trí: trung tâm Hà Nội (Hoàn Kiếm, 21.0285°N, 105.8542°E).
- Thời gian: 13/01/2022 – 08/12/2026 (gần 5 năm, khoảng 43 000 giờ).
- Dữ liệu là **số liệu mô hình** do Weatherbit cung cấp, **không phải số đo trạm quan trắc** (xem mục 2.6).

---

# Chương 2. Mô tả dữ liệu

## 2.1. Nguồn dữ liệu

Dữ liệu được lấy từ **Weatherbit API v2.0** (https://www.weatherbit.io), qua hai endpoint lịch sử:

| Endpoint | Nội dung | Độ phân giải |
|---|---|---|
| `/v2.0/history/airquality` | Nồng độ chất ô nhiễm và AQI | 1 giờ |
| `/v2.0/history/hourly` | Thời tiết quan sát | 1 giờ |

Tham số gọi: `lat=21.0285`, `lon=105.8542`, `start_date`, `end_date`, `key`. API trả về `city_name = Hoàn Kiếm`, `timezone = Asia/Ho_Chi_Minh`. Weatherbit chỉ có dữ liệu chất lượng không khí từ ngày **13/01/2022**, nên đây là ngày bắt đầu của tập dữ liệu.

Cách B dùng thêm dữ liệu **dự báo thời tiết trong quá khứ** từ Open-Meteo (mục 2.7).

## 2.2. Quy trình thu thập

- Script `src/collect_data.py` chia khoảng thời gian thành từng tháng, mỗi tháng gọi API một lần cho mỗi endpoint và lưu thành một file CSV trong `data/raw/<endpoint>/`. Nếu hết lượt gọi (giới hạn 1 500 lượt/ngày) hoặc mất mạng, chạy lại script sẽ bỏ qua các tháng đã tải.
- Mỗi lần gọi được ghi vào `data/download_log.csv` (thời điểm tải, endpoint, khoảng ngày, số bản ghi, mã trạng thái, số lượt còn lại).
- API key đặt trong file `.env` (biến `WEATHERBIT_KEY`), không ghi trong mã nguồn.
- Script `src/check_data.py` gộp các file tháng, bỏ bản ghi trùng, kiểm tra múi giờ và giờ bị thiếu, rồi xuất `data/airquality_hanoi.csv`, `data/weather_hanoi.csv` và báo cáo `data/data_summary.txt`.

**Ngày tải:** 08/12/2026. Tổng cộng 120 lần gọi (60 tháng × 2 endpoint), tất cả đều thành công (HTTP 200).

## 2.3. Kích thước và khoảng thời gian

| Bảng | Số bản ghi | Từ (giờ Hà Nội) | Đến (giờ Hà Nội) | Giờ bị thiếu |
|---|---|---|---|---|
| `airquality_hanoi.csv` | 42 961 | 13/01/2022 00:00 | 08/12/2026 00:00 | 0 |
| `weather_hanoi.csv` | 42 960 | 13/01/2022 07:00 | 08/12/2026 06:00 | 0 |

Có 42 954 giờ có mặt ở cả hai bảng. Số bản ghi mỗi tháng đúng bằng số giờ của tháng (744/720/672/696), trừ tháng đầu và tháng cuối không trọn.

## 2.4. Kiểm tra múi giờ

Đây là điểm cần chú ý khi ghép hai bảng:

- Hai endpoint **hiểu `start_date`/`end_date` khác nhau**. Với `airquality`, ngày được hiểu theo giờ địa phương (UTC+7): yêu cầu ngày 10/10/2026 trả về từ 09/10 17:00 UTC đến 10/10 17:00 UTC (25 bản ghi vì lấy cả hai đầu mút). Với `hourly`, ngày được hiểu theo UTC (00:00 – 23:00 UTC, 24 bản ghi).
- Vì vậy các file tháng của `airquality` bị chồng nhau 1 giờ ở biên; đã bỏ 63 bản ghi trùng.
- Trong cả hai bảng, `timestamp_local − timestamp_utc = +7 giờ` ở 100% bản ghi, và `ts` (Unix) khớp `timestamp_utc` ở 100% bản ghi. Việt Nam không dùng giờ mùa hè nên không có giờ bị lặp hay bị nhảy.
- **Quy ước của nhóm:** ghép bảng theo khóa `ts` (UTC); cột `datetime_local = timestamp_utc + 7h` dùng cho phân tích theo giờ trong ngày, ngày trong tuần, mùa.

## 2.5. Các thuộc tính

**Bảng chất lượng không khí** (đơn vị µg/m³):

| Cột | Ý nghĩa | TB | Trung vị | Min | Max | NaN |
|---|---|---|---|---|---|---|
| `pm25` | PM2.5, **biến mục tiêu** | 49,7 | 39,3 | 1 | 457 | 2 |
| `pm10` | PM10 | 68,0 | 52,3 | 1 | 1 103 | 2 |
| `o3` | Ozone | 51,5 | 40,0 | 0 | 700 | 74 |
| `no2` | NO₂ | 30,8 | 20,3 | 0 | 894 | 74 |
| `so2` | SO₂ | 55,0 | 43,0 | 0 | 721 | 74 |
| `co` | CO | 608 | 201 | 0 | 15 956 | 74 |
| `aqi` | AQI do Weatherbit tính (US EPA), chỉ để đối chiếu | 122,7 | 112 | 4 | 500 | 2 |

**Bảng thời tiết:** `temp`, `app_temp`, `dewpt` (°C); `rh` (%); `pres`, `slp` (mb); `wind_spd`, `wind_gust_spd` (m/s); `wind_dir` (độ); `precip` (mm/h); `clouds` (%); `vis` (km); `uv`; `solar_rad`, `ghi`, `dni`, `dhi` (W/m²); `snow`; `weather_code`, `weather_description`; `pod` (ngày/đêm); `revision_status`. Ví dụ: nhiệt độ trung bình 25,1 °C (7,0 – 41,1 °C), độ ẩm trung bình 78,6 %.

## 2.6. Nhận xét ban đầu

- **Bản chất dữ liệu:** đây là số liệu mô hình (Weatherbit tổng hợp từ các mô hình như CAMS/SILAM cùng dữ liệu đồng hóa), không phải số đo của một trạm quan trắc cụ thể. Kết quả dự báo vì vậy phản ánh khả năng học lại số liệu mô hình, cần lưu ý khi so với số liệu trạm.
- **Mùa vụ rõ rệt:** PM2.5 trung bình cao nhất vào tháng 12 (79,8) và tháng 1 (75,0), thấp nhất vào tháng 7 (28,7) và tháng 8 (30,9).
- **Chu kỳ ngày:** PM2.5 cao vào sáng sớm (06–09 giờ, khoảng 54–55) và tối (20–21 giờ, khoảng 55), thấp vào buổi chiều (14–16 giờ, khoảng 41–42).
- **Phân bố theo các ngưỡng PM2.5 của EPA (bảng cũ):** ≤12: 3,6 %; 12–35,4: 39,0 %; 35,4–55,4: 29,4 %; 55,4–150,4: 25,3 %; 150,4–250,4: 2,3 %; >250,4: 0,4 %. Các lớp *rất xấu* hiếm nên tập phân loại bị **mất cân bằng**.
- PM2.5 tương quan mạnh với PM10 (r = 0,72).
- **Giá trị thiếu:** 2 giờ thiếu PM2.5 (01/07/2022 06:00–07:00); O₃, NO₂, SO₂, CO thiếu 74 giờ (cuối tháng 6 – tháng 7/2022); thời tiết thiếu khoảng 4 giờ mỗi cột.
- **Giá trị bất thường:** có các đỉnh rất cao (PM10 = 1 103, CO = 15 956), cần kiểm tra ở bước tiền xử lý.
- **Bản ghi tạm thời:** 144 giờ cuối của bảng thời tiết (02/12 – 08/12/2026) có `revision_status = interim`, trong đó có vài giờ sau thời điểm tải. Nên loại khỏi tập huấn luyện.

## 2.7. Dữ liệu dự báo thời tiết cho Cách B

**Ý tưởng.** Nhóm xét hai cách xây dựng đầu vào:

- **Cách A (chỉ dùng quan sát):** dự báo PM2.5 tại giờ t + h chỉ dựa trên số liệu quan sát đến giờ t (hai bảng ở mục 2.3).
- **Cách B (thêm dự báo thời tiết):** ngoài những gì Cách A có, còn dùng **bản dự báo thời tiết cho giờ t + h đã được phát ra trước thời điểm t**. Trong thực tế khi vận hành, ta luôn có bản tin dự báo thời tiết, nên dùng nó không vi phạm nguyên tắc chống rò rỉ. Ngược lại, nếu dùng thời tiết **quan sát** tại t + h thì là dùng số liệu tương lai.

**Nguồn.** Weatherbit không cung cấp dự báo trong quá khứ (Historical Forecast) qua API, chỉ cung cấp dưới dạng báo cáo đặt riêng. Vì vậy nhóm dùng **Open-Meteo Previous Runs API** (https://open-meteo.com, miễn phí, giấy phép CC BY 4.0). Với mỗi giờ X, API trả về giá trị dự báo cho giờ X từ lần chạy mô hình cách đó khoảng 1 ngày (`_d1`, thời gian dự báo trước 24–47 giờ) và khoảng 2 ngày (`_d2`, 48–71 giờ). Mô hình được chọn là `best_match`; ô lưới gần nhất là 21,054°N, 105,898°E.

**Quy tắc dùng (chống rò rỉ).** Khi dự báo cho giờ t + h, chỉ lấy bản dự báo cho giờ t + h:

- dùng `_d1` khi h ≤ 18 giờ (đã trừ khoảng 6 giờ để bản dự báo được công bố);
- dùng `_d2` khi 18 < h ≤ 42 giờ.

**Thu thập.** Script `src/collect_forecast.py` tải theo từng năm (5 lần gọi, ngày tải 08/12/2026, nhật ký trong `data/forecast_download_log.csv`). Script `src/check_forecast.py` gộp dữ liệu, kiểm tra và xuất `data/forecast_hanoi.csv` cùng `data/forecast_summary.txt`. Khóa ghép vẫn là `ts` (UTC), giống Cách A.

**Kích thước.** Open-Meteo chỉ lưu đủ các biến từ 20/01/2024; trước đó chỉ có nhiệt độ. Bảng cuối cùng có **25 284 giờ** (20/01/2024 19:00 – 09/12/2026 06:00 giờ Hà Nội), không thiếu giờ nào, không có giá trị NaN. Có 8 biến, mỗi biến 2 tầm dự báo: nhiệt độ, độ ẩm, lượng mưa, tốc độ gió (m/s), hướng gió, áp suất bề mặt, độ che phủ mây, bức xạ sóng ngắn.

**Độ tin cậy của dự báo** (so với quan sát Weatherbit trên 25 260 giờ trùng nhau):

| Biến | MAE (`_d1`) | r (`_d1`) | MAE (`_d2`) | r (`_d2`) |
|---|---|---|---|---|
| Nhiệt độ (°C) | 1,10 | 0,967 | 1,21 | 0,955 |
| Độ ẩm (%) | 5,63 | 0,846 | 6,04 | 0,828 |
| Áp suất (mb) | 1,28 | 0,992 | 1,45 | 0,990 |
| Tốc độ gió (m/s) | 0,79 | 0,571 | 0,83 | 0,535 |
| Lượng mưa (mm/h) | 0,40 | 0,264 | 0,40 | 0,238 |

Nhiệt độ, độ ẩm và áp suất được dự báo khá sát. Gió và nhất là mưa kém hơn nhiều, nên phần đóng góp của Cách B chủ yếu đến từ các biến nhiệt – ẩm – áp. Dự báo phát ra trước 1 ngày luôn tốt hơn bản phát ra trước 2 ngày.

**Hệ quả cho thực nghiệm.** Cách B chỉ có dữ liệu từ 01/2024, nên khi so sánh hai cách cần đánh giá trên **cùng một tập kiểm tra** thuộc giai đoạn 2024–2026.

## 2.8. Lưu ý về bảo mật và nguồn dữ liệu

API key Weatherbit không có trong mã nguồn hay file nộp; cách cấu hình được ghi trong `readme.txt` (mục 3). Open-Meteo không cần key. Theo giấy phép CC BY 4.0, báo cáo phải ghi nguồn "Weather data by Open-Meteo.com".
