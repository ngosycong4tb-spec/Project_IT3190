# Chạy phần tích hợp của TV5

Giải nén dự án. Giải nén bộ mô hình Random Forest để thư mục `models/` nằm cạnh `requirements.txt`. Mở PowerShell tại thư mục này và dùng Python 3.12 trở lên cho bộ mô hình đã lưu.

```powershell
python -m pip install -r requirements.txt "scikit-learn==1.10.0"
python -m src.app --models models
```

Mở [http://127.0.0.1:8765](http://127.0.0.1:8765). Giao diện tự chọn **Mô hình TV3** và chạy tại **08:00 ngày 15/10/2026**, giờ Hà Nội. Hệ thống dùng các CSV đã lưu và tái tạo đặc trưng bằng mô-đun TV2. Chọn **Chạy dự báo** để đổi mốc, lọc kết quả hoặc tải CSV. Dùng `--port 8766` nếu cổng mặc định đang bận.

- Chạy `python -m src.app` để mở riêng chế độ demo. Demo giữ PM2.5 tại giờ phát cho 72 giờ đầu và dùng trung vị theo tháng và giờ cho ngày 4–7.
- Chạy `python -m src.pipeline --models models --at 2026-10-15T08:00 --output du_bao_tv5.csv` để xuất đủ 168 giờ ở chế độ mô hình.
- **AQI:** mặc định EPA 2012. Chọn EPA 2024 trên giao diện hoặc thêm `--standard 2024` vào lệnh `src.pipeline`.
- **API key:** dự báo trên dữ liệu đã lưu không cần khóa. Nếu TV1 chạy lại script thu thập, sao chép `.env.example` thành `.env` và điền `WEATHERBIT_KEY`. Giữ `.env` ở máy chạy, ngoài tệp nén nộp bài và Git.

## Định dạng thư mục mô hình TV3

`models/metadata.json` ghi loại mô hình và thứ tự cột đặc trưng cho cách A và B. Với Random Forest, thư mục có các tệp từ `rf_A_h01.joblib` đến `rf_A_h72.joblib` và `rf_B_h01.joblib` đến `rf_B_h42.joblib`. Pipeline kiểm tra đủ 114 tệp và đối chiếu đặc trưng với dữ liệu TV2 trước khi chạy. Mỗi mô hình dự báo PM2.5 theo µg/m³ ở một chân trời cụ thể.

Bộ Random Forest được huấn luyện bằng hàm `export_production_models` từ mã TV3. Cấu hình lấy theo hàng có MAE thấp nhất trong bảng tinh chỉnh validation TV3, với 150 cây, độ sâu tối đa 10, `min_samples_leaf=10`, `max_features=0.5` và `random_state=42`. Mô hình triển khai dùng tập Train + Validation theo quy trình của TV3. Phiên bản môi trường xuất mô hình nằm trong `models/metadata.json`.

`--models` cũng nhận một tệp joblib đã gộp với các khóa `(cách, số giờ)`. Chỉ nạp tệp được tạo từ mã của nhóm hoặc từ nguồn tin cậy. Khi hợp nhất vào Git của nhóm, đưa các thay đổi mã và báo cáo của TV5 lên nhánh `tv5-tich-hop`. Đặt bộ mô hình đã xuất ở `models/` trên máy chạy.

## Kiểm thử

```powershell
python -m unittest discover -s tests -v
python tests/test_leakage.py
```

Bộ kiểm thử TV5 kiểm tra hai cách nạp mô hình, ranh giới `+42/+43` và `+72/+73`, lỗi sai thứ tự cột và trường hợp thiếu tệp dự báo. Báo cáo TV5 ghi kết quả kiểm thử với bộ Random Forest đã huấn luyện.
