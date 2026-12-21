# Hệ thống tích hợp và cách sử dụng

## 1. Luồng xử lý của hệ thống

Giao diện của nhóm cho phép chọn thời điểm phát dự báo theo giờ Hà Nội tại Hoàn Kiếm. Hệ thống chạy lại một mốc lịch sử bằng dữ liệu đã lưu. Với mỗi giờ đích, kết quả gồm nồng độ PM2.5 (µg/m³), AQI quy đổi từ PM2.5, mức ô nhiễm và phương pháp tạo giá trị.

Pipeline dùng chung bước tiền xử lý và tạo đặc trưng của TV2. Ở thời điểm phát dự báo \(t\), dữ liệu quan sát được cắt đến hết giờ \(t\). Cách A dùng các đặc trưng quan sát đến \(t\), còn cách B dùng thêm dự báo thời tiết cho giờ đích đã phát trước \(t\). Pipeline kiểm tra thời điểm tham chiếu của các đặc trưng để tránh tự chuyển kết quả sang một giờ sớm hơn khi đầu vào thiếu dữ liệu. Mô-đun AQI của TV4 quy đổi đầu ra PM2.5 và phân loại thành năm mức ô nhiễm. Giao diện mặc định dùng bảng breakpoint EPA 2012 theo cấu hình hiện tại của mô-đun và cho phép chọn EPA 2024.

| Khoảng thời gian | Mô hình Random Forest của TV3 | Chế độ demo |
| --- | --- | --- |
| +1 đến +42 giờ | Trung bình hai dự báo từ mô hình A và B | Giữ PM2.5 tại giờ đã chọn |
| +43 đến +72 giờ | Dự báo từ mô hình A | Giữ PM2.5 tại giờ đã chọn |
| +73 đến +168 giờ | Trung vị lịch sử theo tháng và giờ Hà Nội, tính trên tập huấn luyện | Cùng quy tắc trung vị theo tháng và giờ |

## 2. Cách sử dụng

Đặt thư mục `models/` cạnh `requirements.txt`, cài thư viện theo `HUONG_DAN_TV5.md` và chạy `python -m src.app --models models`. Mở địa chỉ `http://127.0.0.1:8765`. Giao diện chọn chế độ **Mô hình TV3** tại mốc mặc định **08:00 ngày 15/10/2026** theo giờ Hà Nội. Người dùng có thể đổi ngày, giờ phát dự báo hoặc bảng quy đổi AQI, rồi chạy lại. Bảng kết quả cung cấp bộ lọc theo khoảng thời gian và nút tải CSV.

Chế độ demo dùng các tệp CSV đã lưu. API key Weatherbit phục vụ bước thu thập của TV1 và được đọc qua `WEATHERBIT_KEY` trong `.env`. Khi đóng gói bài nộp, sử dụng `.env.example` để minh họa cấu hình và giữ `.env` chứa khóa thật ở máy chạy.

## 3. Khó khăn và cách xử lý

- **Căn chỉnh thời gian.** Hệ thống xử lý theo mốc UTC ở tầng tiền xử lý và dùng giờ Hà Nội khi nhập và hiển thị. Giờ đích được xác định bằng mốc phát dự báo cộng số giờ cần dự báo.
- **Giới hạn đầu vào.** Thời tiết chỉ được đưa vào từ các dòng đã chốt. Khi không đủ đặc trưng hoặc thiếu bản dự báo thời tiết cho một chân trời, chế độ mô hình yêu cầu người dùng chọn mốc khác.
- **Thay đổi phương pháp theo kỳ hạn.** Giao diện dùng hai kiểu nét để phân biệt 72 giờ đầu và các giá trị theo mùa từ giờ +73. Cột nguồn kết quả ghi rõ phương pháp cho từng giờ.
- **Bàn giao mô hình.** TV5 đọc trực tiếp `metadata.json` và 114 tệp mô hình xuất từ mã TV3. Pipeline đối chiếu các mốc dự báo và thứ tự đặc trưng với mô-đun TV2 trước khi chạy. Bộ chạy thử được huấn luyện lại theo cấu hình Random Forest TV3 chọn trên tập Validation, rồi fit trên Train + Validation theo quy trình xuất của TV3.

## 4. Kiểm thử tích hợp

TV5 đã nạp đủ **114 mô hình Random Forest** và trả **168 dòng** tại mốc phát **08:00 ngày 15/10/2026** theo giờ Hà Nội. Kết quả tại +1 giờ là **85,28 µg/m³**, tương ứng với **AQI 166 (mức Xấu)** theo bảng EPA 2012. Phản hồi của ứng dụng khớp với CSV từ dòng lệnh ở cả 168 giờ. Giờ đích cuối cùng là **08:00 ngày 22/10/2026**.

**22 ca kiểm thử Python đạt**, gồm 9 ca TV2, 7 ca TV4 và 6 ca TV5. Các ca TV5 kiểm tra nạp mô hình, thứ tự cột, tệp còn thiếu và ranh giới chuyển phương pháp ở +43 và +73 giờ. Giao diện sử dụng kết quả Random Forest để hiển thị 168 dòng, lọc 24 giờ, tải CSV và đổi bảng EPA.

![Giao diện ở chế độ Mô hình TV3](figures/TV5_giao_dien_tv3.png)

## 5. Kết luận và phạm vi

Hệ thống nối dữ liệu lịch sử, bước tạo đặc trưng, mô hình hồi quy và phép quy đổi AQI trong một luồng dùng chung cho dòng lệnh và giao diện web. Người dùng có thể xem 168 giờ và tải kết quả. Bộ dữ liệu chất lượng không khí đến từ sản phẩm mô hình CAMS/SILAM do Weatherbit tổng hợp tại vị trí nghiên cứu. Kết quả trên giao diện là AQI theo PM2.5. Phần đánh giá mô hình PM2.5 và chất lượng phân loại dùng kết quả do TV3 và TV4 báo cáo sau khi chốt mô hình.

**Nguồn trong dự án:** `src/README_TV2.md`, `src/aqi.py`, `readme.txt` và kế hoạch phân công IT3190. Weather data by Open-Meteo.com.
