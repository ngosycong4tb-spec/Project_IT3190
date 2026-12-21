# Chạy phần tích hợp của TV5

Mở PowerShell ở thư mục có `requirements.txt`. Dùng Python 3.10 trở lên.

```powershell
python -m pip install -r requirements.txt
python -m src.app
```

Mở [http://127.0.0.1:8765](http://127.0.0.1:8765). Hệ thống tự đọc CSV đã lưu và tính tham số từ dữ liệu huấn luyện qua mô-đun TV2. Mốc demo mặc định là **08:00 ngày 15/10/2026**, giờ Hà Nội. Chọn **Chạy dự báo** để đổi mốc, lọc kết quả hoặc tải CSV. Dùng `--port 8766` nếu cổng mặc định đang bận.

- **Demo:** giữ PM2.5 tại giờ phát cho 72 giờ đầu, dùng trung vị theo tháng và giờ cho ngày 4–7.
- **Dòng lệnh:** `python -m src.pipeline --at 2026-10-15T08:00 --output du_bao_tv5.csv` xuất đầy đủ 168 giờ.
- **AQI:** mặc định EPA 2012. Chọn EPA 2024 trên giao diện hoặc thêm `--standard 2024` vào lệnh `src.pipeline`.
- **API key:** dự báo trên dữ liệu đã lưu không cần khóa. Nếu TV1 chạy lại script thu thập, sao chép `.env.example` thành `.env` và điền `WEATHERBIT_KEY`. Giữ `.env` ở máy chạy, ngoài tệp nén nộp bài và Git.

## Khi nhận mô hình TV3

TV3 cung cấp bộ mô hình đã fit bằng danh sách cột theo đúng thứ tự từ `src.preprocess.load_dataset(mode, h)`, chia tập theo mốc của TV2. Tệp joblib chứa một dictionary với 72 khóa `("A", h)` và 42 khóa `("B", h)`. Mỗi giá trị triển khai `predict(X)` và trả nồng độ PM2.5 theo µg/m³. TV3 ghi kèm phiên bản Python và thư viện đã dùng để TV5 tái lập môi trường.

Ví dụ lệnh lưu trên máy TV3 với `models` là dictionary của các mô hình đã fit:

```python
from pathlib import Path
import joblib

Path("models").mkdir(exist_ok=True)
joblib.dump(models, "models/tv3_regression.joblib")
```

Trên máy TV5, chỉ nạp tệp joblib do TV3 bàn giao hoặc do bạn tự tạo. Chạy:

```powershell
python -m src.app --models models/tv3_regression.joblib
python -m src.pipeline --models models/tv3_regression.joblib --at 2026-10-15T08:00 --output du_bao_tv5.csv
```

Giao diện có thêm lựa chọn **Mô hình TV3**. Hợp nhất thay đổi trên nhánh `tv5-tich-hop` của bản clone Git bằng pull request theo quy ước nhóm. Trong bản giao này, `src/pipeline.py`, `src/app.py`, `src/tv5_web/`, `tests/test_tv5_pipeline.py`, `bao_cao/TV5_*`, `HUONG_DAN_TV5.md` và mục TV5 trong `requirements.txt` là phần cần đưa lên nhánh.

## Kiểm thử

```powershell
python -m unittest discover -s tests -v
python tests/test_leakage.py
```

Bộ kiểm thử TV5 dùng mô hình thử nghiệm có đầu ra cố định để kiểm tra luồng A/B, ranh giới `+42/+43` và `+72/+73` giờ và lỗi thiếu dự báo. Bộ kiểm thử độc lập với việc bàn giao mô hình chính thức.
