# Chương 5. Tính chỉ số AQI và phân loại mức ô nhiễm

## 5.1. Cơ sở tính chỉ số AQI theo chuẩn US EPA

### 5.1.1. Công thức nội suy tuyến tính và bảng breakpoint

Sau khi mô hình hồi quy dự đoán nồng độ bụi mịn PM2.5 theo giờ (Chương 4), hệ thống quy đổi nồng độ chất ô nhiễm sang chỉ số chất lượng không khí (AQI, thang 0–500) theo tài liệu hướng dẫn kỹ thuật của Cơ quan Bảo vệ Môi trường Hoa Kỳ (US EPA). Với mỗi chất ô nhiễm $p$, chỉ số phụ $I_p$ được tính bằng phép nội suy tuyến tính:

$$I_p = \text{round}\left(\frac{I_{\text{Hi}} - I_{\text{Lo}}}{BP_{\text{Hi}} - BP_{\text{Lo}}} \times (C_p - BP_{\text{Lo}}) + I_{\text{Lo}}\right)$$

Trong đó:

- $C_p$ là nồng độ chất ô nhiễm đã được **cắt phần thập phân** (_truncate_, không làm tròn lên) theo quy chuẩn EPA: PM2.5 và CO giữ 1 chữ số thập phân; PM10, O₃, NO₂ và SO₂ lấy phần nguyên.
- $[BP_{\text{Lo}}, BP_{\text{Hi}}]$ là khoảng ngưỡng nồng độ (_breakpoint_) chứa $C_p$, và $[I_{\text{Lo}}, I_{\text{Hi}}]$ là khoảng điểm AQI tương ứng.
- Để đảm bảo an toàn khi nối với đầu ra của mô hình hồi quy (đặc biệt Hồi quy tuyến tính đôi khi sinh ra giá trị âm ở các giờ không khí sạch), giá trị đầu vào $C_p < 0$ được chặn dưới bằng $0$ và giá trị vượt trần bảng EPA được chặn trên ở mức AQI $= 500$.

Trước khi tra bảng cho bài toán tổng hợp nhiều chất, các khí O₃, NO₂, SO₂ và CO (đơn vị µg/m³ trong bảng `data/airquality_hanoi.csv`) được quy đổi sang đơn vị chuẩn EPA là ppb (với O₃, NO₂, SO₂) và ppm (với CO) tại điều kiện tiêu chuẩn 25 °C, 1 atm ($V_{\text{mol}} = 24{,}45\text{ L/mol}$). Chỉ số AQI tổng hợp tại mỗi thời điểm lấy giá trị lớn nhất trong các chỉ số phụ:

$$\text{AQI}_{\text{tổng hợp}} = \max\left(\text{AQI}_{\text{PM2.5}},\; \text{AQI}_{\text{PM10}},\; \text{AQI}_{\text{O}_3},\; \text{AQI}_{\text{NO}_2},\; \text{AQI}_{\text{SO}_2},\; \text{AQI}_{\text{CO}}\right)$$

**Bảng 5.1.** Ngưỡng phân khoảng (breakpoint) của PM2.5 theo chuẩn US EPA 2012 (đơn vị µg/m³):

| Khoảng PM2.5 ($BP_{\text{Lo}}$ – $BP_{\text{Hi}}$) | Khoảng AQI ($I_{\text{Lo}}$ – $I_{\text{Hi}}$) | Mức phân loại của nhóm |
| -------------------------------------------------- | ---------------------------------------------- | ---------------------- |
| 0,0 – 12,0                                         | 0 – 50                                         | Tốt                    |
| 12,1 – 35,4                                        | 51 – 100                                       | Trung bình             |
| 35,5 – 55,4                                        | 101 – 150                                      | Kém                    |
| 55,5 – 150,4                                       | 151 – 200                                      | Xấu                    |
| 150,5 – 250,4                                      | 201 – 300                                      | Rất xấu                |
| 250,5 – 500,4                                      | 301 – 500                                      | Rất xấu (gộp)          |

### 5.1.2. Thuật toán NowCast 12 giờ cho dữ liệu theo giờ

Do bảng breakpoint PM2.5 của US EPA vốn được thiết kế cho nồng độ trung bình 24 giờ, khi chuyển đổi số liệu theo từng giờ sang AQI, EPA đề xuất thuật toán **NowCast** dựa trên cửa sổ 12 giờ gần nhất $[C_{t-11}, \dots, C_t]$:

- Chỉ tính khi có ít nhất 2 trong 3 giờ gần nhất ($t, t-1, t-2$) có dữ liệu hợp lệ.
- Xác định hệ số suy giảm theo độ biến động $w = \max\left(0{,}5,\; 1 - \frac{C_{\max} - C_{\min}}{C_{\max}}\right)$, sau đó tính trung bình có trọng số giảm dần theo lũy thừa của $w$ (khi $w = 0{,}5$ dùng lũy thừa $i+1$, khi $w > 0{,}5$ dùng lũy thừa $i$).
- **Nguyên tắc chống rò rỉ dữ liệu:** khi áp dụng NowCast cho chuỗi dự báo đa mốc $t + h$ (từ 1 giờ đến 7 ngày), cửa sổ 12 giờ chỉ được ghép từ các giá trị quan sát đến thời điểm $t$ kết hợp với các giá trị **đã dự báo** từ $t+1$ đến $t+h$, tuyệt đối không sử dụng giá trị thực đo của tương lai.

## 5.2. Phân loại 5 mức ô nhiễm và đối chiếu trên dữ liệu Hà Nội

### 5.2.1. Quy tắc ánh xạ sang 5 mức

Thang gốc của US EPA gồm 6 mức (mức thứ 6 là _Nguy hại_ khi AQI $> 300$). Để phù hợp với phạm vi bài toán và đặc thù phân bố dữ liệu tại Hà Nội (tỷ lệ giờ có PM2.5 $> 250{,}4\text{ µg/m}^3$ chỉ chiếm khoảng 0,4 %), nhóm thống nhất gộp toàn bộ các giờ có AQI $> 200$ vào mức thứ 5 (**Rất xấu**):

| Mã lớp | Mức ô nhiễm | Khoảng AQI | Mã màu    | Khuyến nghị sức khỏe                                                          |
| ------ | ----------- | ---------- | --------- | ----------------------------------------------------------------------------- |
| 0      | Tốt         | 0 – 50     | `#00E400` | Chất lượng không khí tốt, phù hợp mọi hoạt động ngoài trời                    |
| 1      | Trung bình  | 51 – 100   | `#FFFF00` | Chấp nhận được; nhóm nhạy cảm hạn chế vận động mạnh ngoài trời                |
| 2      | Kém         | 101 – 150  | `#FF7E00` | Trẻ em, người già và người có bệnh hô hấp hạn chế ra ngoài                    |
| 3      | Xấu         | 151 – 200  | `#FF0000` | Hạn chế hoạt động ngoài trời, đeo khẩu trang lọc bụi mịn                      |
| 4      | Rất xấu     | > 200      | `#8F3F97` | Cảnh báo sức khỏe nghiêm trọng: tránh ra ngoài, đóng kín cửa và lọc không khí |

### 5.2.2. Đối chiếu chuẩn EPA và phân tích dữ liệu lịch sử (2022–2026)

Module `src/aqi.py` được chạy đối chiếu trực tiếp trên `42 959` giờ hợp lệ (trong tổng số `42 961` bản ghi của `data/airquality_hanoi.csv`, trừ 2 giờ thiếu dữ liệu ngày 01/07/2022) với cột `aqi` gốc của Weatherbit:

| Phương pháp tính từ PM2.5                | MAE so với `aqi` Weatherbit (điểm) | Tỷ lệ khớp chính xác |
| ---------------------------------------- | ---------------------------------- | -------------------- |
| Chuẩn US EPA 2012 (theo giờ)             | 8,99                               | 37,46 %              |
| Chuẩn US EPA 2024 (theo giờ)             | 9,54                               | 12,49 %              |
| Chuẩn US EPA 2012 kết hợp NowCast 12 giờ | 14,39                              | —                    |

Kết quả cho thấy chuẩn **US EPA 2012 theo giờ** sát với cột tham chiếu Weatherbit nhất (tỷ lệ khớp chính xác cao gấp 3 lần chuẩn 2024) và đồng nhất hoàn toàn với phân tích mô tả dữ liệu ở Chương 2. Do đó, nhóm chọn chuẩn US EPA 2012 làm chuẩn thống nhất cho toàn bộ hệ thống đánh giá và giao diện.

Khi tính **AQI tổng hợp trên cả 6 chất ô nhiễm** (`42 887` giờ có đủ cả 6 cột, loại 74 giờ thiếu khí O₃/NO₂/SO₂/CO), **PM2.5 là chất gây ô nhiễm chi phối tới 92,93 % thời gian** (`39 856` giờ), bỏ xa O₃ (`4,50 %`), SO₂ (`1,35 %`), PM10 (`0,68 %`), NO₂ (`0,46 %`) và CO (`0,07 %`). Kết quả này khẳng định việc tập trung mô hình hồi quy vào biến mục tiêu PM2.5 rồi suy ra AQI là có cơ sở thực tiễn vững chắc cho khu vực Hà Nội.

![Tỷ lệ chất gây ô nhiễm chi phối AQI tổng hợp](figures/tv4_chat_o_nhiem_chinh.png)

Phân bố 5 mức ô nhiễm trên `42 959` giờ dữ liệu lịch sử (theo PM2.5, chuẩn EPA 2012):

| Mức ô nhiễm | Số giờ | Tỷ lệ (%) |
| ----------- | ------ | --------- |
| Tốt         | 1 533  | 3,57      |
| Trung bình  | 16 761 | 39,02     |
| Kém         | 12 627 | 29,39     |
| Xấu         | 10 881 | 25,33     |
| Rất xấu     | 1 157  | 2,69      |

![Phân bố 5 mức AQI từ PM2.5 tại Hà Nội giai đoạn 2022–2026](figures/tv4_phan_bo_5_muc_lich_su.png)

**Nhận xét quan trọng:** Tập dữ liệu có hiện tượng **mất cân bằng lớp** rõ rệt — hai lớp biên là _Tốt_ (`3,57 %`) và _Rất xấu_ (`2,69 %`) chiếm tỷ lệ rất nhỏ so với _Trung bình_ (`39,02 %`) và _Kém_ (`29,39 %`). Ngoài ra, như đã lưu ý ở Chương 2, nguồn dữ liệu Weatherbit là số liệu mô hình (CAMS/SILAM), không phải số đo trạm quan trắc mặt đất nên các đỉnh cực đoan có thể bị làm mịn hơn thực tế. Vì vậy, khi đánh giá phân loại ở mục sau, nhóm sử dụng song song **Accuracy**, **Macro-F1**, **Weighted-F1** và đặc biệt theo dõi **Recall ở hai mức nguy hiểm (Xấu và Rất xấu)**.

## 5.3. Kết quả phân loại theo chân trời dự báo (1 giờ – 7 ngày)

> _(Phần này sẽ được điền ngay sau khi TV3 hoàn thành file dự đoán và chạy lệnh `python src/aqi.py --eval ...`. Lưu ý: khi so sánh Cách A và Cách B, cả hai được đánh giá trên cùng tập kiểm tra thuộc giai đoạn 2024–2026; dữ liệu dự báo thời tiết Cách B sử dụng nguồn "Weather data by Open-Meteo.com".)_

### 5.3.1. Bảng tổng hợp hiệu năng phân loại theo các mốc thời gian

_(Dán bảng Markdown tự sinh từ lệnh `python src/aqi.py --eval ...` vào đây)_

| Chân trời         | Mô hình                       | Số mẫu   | Accuracy | Macro-F1 | Weighted-F1 | Recall (Xấu) | Recall (Rất xấu) |
| ----------------- | ----------------------------- | -------- | -------- | -------- | ----------- | ------------ | ---------------- |
| +1 giờ            | Hồi quy tuyến tính (Baseline) | `[điền]` | `[điền]` | `[điền]` | `[điền]`    | `[điền]`     | `[điền]`         |
| +1 giờ            | Rừng ngẫu nhiên               | `[điền]` | `[điền]` | `[điền]` | `[điền]`    | `[điền]`     | `[điền]`         |
| +24 giờ (1 ngày)  | Hồi quy tuyến tính (Baseline) | `[điền]` | `[điền]` | `[điền]` | `[điền]`    | `[điền]`     | `[điền]`         |
| +24 giờ (1 ngày)  | Rừng ngẫu nhiên               | `[điền]` | `[điền]` | `[điền]` | `[điền]`    | `[điền]`     | `[điền]`         |
| +72 giờ (3 ngày)  | Hồi quy tuyến tính (Baseline) | `[điền]` | `[điền]` | `[điền]` | `[điền]`    | `[điền]`     | `[điền]`         |
| +72 giờ (3 ngày)  | Rừng ngẫu nhiên               | `[điền]` | `[điền]` | `[điền]` | `[điền]`    | `[điền]`     | `[điền]`         |
| +168 giờ (7 ngày) | Hồi quy tuyến tính (Baseline) | `[điền]` | `[điền]` | `[điền]` | `[điền]`    | `[điền]`     | `[điền]`         |
| +168 giờ (7 ngày) | Rừng ngẫu nhiên               | `[điền]` | `[điền]` | `[điền]` | `[điền]`    | `[điền]`     | `[điền]`         |

### 5.3.2. Biến thiên độ chính xác từ 1 giờ đến 7 ngày

![Xu hướng Accuracy và Macro-F1 từ 1 giờ đến 7 ngày](figures/tv4_horizon_curves.png)

_(Gợi ý nhận xét sau khi có hình:)_

- Tại mốc ngắn hạn (`+1h` đến `+6h`), hiệu năng phân loại đạt mức cao nhờ tính tự tương quan mạnh của chuỗi PM2.5.
- Khi tăng chân trời lên trung hạn (`+24h` – `+72h`) và dài hạn (`+120h` – `+168h`), Accuracy và Macro-F1 suy giảm dần do sai số tích lũy và biến động thời tiết bất ngờ.
- So sánh chênh lệch giữa mô hình chính (Rừng ngẫu nhiên) so với Baseline (Hồi quy tuyến tính), và so sánh Cách A với Cách B trên tập test 2024–2026 (nếu có).

## 5.4. Phân tích ma trận nhầm lẫn và các lỗi sai phổ biến

_(Chèn 2–4 hình ma trận nhầm lẫn tiêu biểu sinh ra trong `bao_cao/figures/`, ví dụ mốc `+1h`, `+24h` và `+168h` của mô hình chính)_

- `![Ma trận nhầm lẫn mốc +1h](figures/cm_y_pred_rf_1h.png)`
- `![Ma trận nhầm lẫn mốc +24h](figures/cm_y_pred_rf_24h.png)`
- `![Ma trận nhầm lẫn mốc +168h](figures/cm_y_pred_rf_168h.png)`

**Các điểm cần phân tích sau khi nhìn ma trận nhầm lẫn:**

1. **Nhầm lẫn giữa các lớp liền kề:** Phần lớn lỗi dự đoán sai rơi vào các ô sát đường chéo chính (ví dụ _Trung bình_ ↔ _Kém_ hoặc _Kém_ ↔ _Xấu_) do giá trị PM2.5 nằm gần biên breakpoint (`35,4` hoặc `55,4 µg/m³`), nơi chỉ lệch 1–2 µg/m³ đã đổi nhãn lớp.
2. **Hiện tượng dự báo thấp ở các đỉnh ô nhiễm (lớp Rất xấu):** Do đặc tính trung bình hóa của mô hình hồi quy (đặc biệt khi dự báo xa 3–7 ngày) cộng với tỷ lệ mẫu lớp _Rất xấu_ chỉ chiếm `2,69 %`, mô hình có xu hướng kéo dự đoán về gần giá trị trung bình, dẫn đến Recall lớp _Rất xấu_ thấp hơn các lớp giữa.
3. **Ý nghĩa ứng dụng thực tế:** Trong bài toán cảnh báo sức khỏe, bỏ sót một giờ _Xấu/Rất xấu_ (False Negative) nghiêm trọng hơn báo nhầm từ _Trung bình_ lên _Kém_ (False Positive). Vì vậy, các hướng cải tiến tiếp theo có thể cân nhắc gán trọng số lớn hơn cho các giờ ô nhiễm cao khi huấn luyện mô hình hồi quy.

---

**Tài liệu tham khảo và mã nguồn sử dụng trong Chương 5:**

- U.S. Environmental Protection Agency (US EPA), _Technical Assistance Document for the Reporting of Daily Air Quality – the Air Quality Index (AQI)_.
- Thư viện Python sử dụng: `numpy`, `pandas`, `scikit-learn` (tính `accuracy_score`, `f1_score`, `confusion_matrix`, `classification_report`), `matplotlib`, `seaborn`.
- Nguồn dữ liệu dự báo thời tiết Cách B (khi đối chiếu): _Weather data by Open-Meteo.com_ (giấy phép CC BY 4.0).
