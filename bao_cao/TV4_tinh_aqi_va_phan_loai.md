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

Module `src/aqi.py` được chạy đối chiếu trực tiếp trên `42 959` giờ hợp lệ từ bảng `data/airquality_hanoi.csv` (trong tổng số `42 961` bản ghi gốc, trừ 2 giờ thiếu dữ liệu ngày 01/07/2022) với cột `aqi` tham chiếu của Weatherbit. _(Lưu ý: phần đối chiếu chuẩn EPA này dùng toàn bộ bảng chất lượng không khí gốc; còn phần đánh giá mô hình ở mục 5.3–5.4 sử dụng đúng tập kiểm tra đã loại 144 giờ `interim` của bảng thời tiết, thống nhất hoàn toàn với Chương 3 và Chương 4.)_

| Phương pháp tính từ PM2.5                | MAE so với `aqi` Weatherbit (điểm) | Tỷ lệ khớp chính xác |
| ---------------------------------------- | ---------------------------------- | -------------------- |
| Chuẩn US EPA 2012 (theo giờ)             | 8,99                               | 37,46 %              |
| Chuẩn US EPA 2024 (theo giờ)             | 9,54                               | 12,49 %              |
| Chuẩn US EPA 2012 kết hợp NowCast 12 giờ | 14,39                              | —                    |

Kết quả cho thấy chuẩn **US EPA 2012 theo giờ** sát với cột tham chiếu Weatherbit nhất (tỷ lệ khớp chính xác cao gấp 3 lần chuẩn 2024) và đồng nhất hoàn toàn với phân tích mô tả dữ liệu ở Chương 2. Do đó, nhóm chọn chuẩn US EPA 2012 làm chuẩn thống nhất cho toàn bộ hệ thống đánh giá và giao diện (vẫn hỗ trợ tùy chọn chuyển sang chuẩn 2024 trong `src/aqi.py`).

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

Toàn bộ kết quả phân loại được đánh giá bằng lệnh `python src/aqi.py --eval data/processed/test_predictions.csv` trên tập kiểm tra độc lập kéo dài trọn 1 năm (**01/12/2025 – 01/12/2026**, ~8 700 giờ/mốc), áp dụng đúng phương án chốt của nhóm:

- **1 – 42 giờ:** Kết hợp 50/50 giữa Cách A (chỉ quan sát) và Cách B (thêm dự báo thời tiết _Weather data by Open-Meteo.com_, đánh giá trên cùng tập test).
- **43 – 72 giờ:** Chỉ sử dụng Cách A.
- **Ngày 4 – 7 (+120 giờ, +168 giờ):** Chuyển sang _Climatology_ (trung vị PM2.5 theo tháng và giờ Hà Nội tính trên tập train).

### 5.3.1. Bảng tổng hợp hiệu năng phân loại theo các mốc thời gian

| Chân trời             | Chế độ      | Mô hình                    | Số mẫu | Accuracy   | Macro-F1   | Weighted-F1 | Recall (Xấu) | Recall (Rất xấu) |
| --------------------- | ----------- | -------------------------- | ------ | ---------- | ---------- | ----------- | ------------ | ---------------- |
| **+1 giờ**            | Baseline    | Persistence                | 8 783  | 0,7526     | **0,6680** | **0,7526**  | 0,8067       | **0,5957**       |
| +1 giờ                | A+B (50/50) | Linear Regression          | 8 783  | 0,7319     | 0,6336     | 0,7293      | 0,8261       | 0,4362           |
| +1 giờ                | A+B (50/50) | **Random Forest**          | 8 783  | **0,7582** | 0,6186     | 0,7523      | **0,8598**   | 0,3830           |
| +1 giờ                | A+B (50/50) | HistGradientBoosting       | 8 783  | 0,7515     | 0,6189     | 0,7459      | 0,8438       | 0,4255           |
| **+3 giờ**            | Baseline    | Persistence                | 8 781  | 0,6343     | **0,5324** | 0,6343      | 0,7074       | **0,4521**       |
| +3 giờ                | A+B (50/50) | Linear Regression          | 8 781  | 0,6216     | 0,5009     | 0,6177      | 0,7745       | 0,2394           |
| +3 giờ                | A+B (50/50) | **Random Forest**          | 8 781  | 0,6494     | 0,4352     | 0,6377      | **0,7815**   | 0,0745           |
| +3 giờ                | A+B (50/50) | HistGradientBoosting       | 8 781  | **0,6602** | 0,4829     | **0,6520**  | 0,7601       | 0,2021           |
| **+6 giờ**            | Baseline    | Persistence                | 8 778  | 0,5636     | **0,4876** | 0,5635      | 0,6288       | **0,3989**       |
| +6 giờ                | A+B (50/50) | Linear Regression          | 8 778  | 0,5881     | 0,4501     | 0,5815      | **0,7606**   | 0,1223           |
| +6 giờ                | A+B (50/50) | **Random Forest**          | 8 778  | 0,5954     | 0,3928     | 0,5841      | 0,7178       | 0,0638           |
| +6 giờ                | A+B (50/50) | HistGradientBoosting       | 8 778  | **0,6083** | 0,4196     | **0,5996**  | 0,7025       | 0,1064           |
| **+12 giờ**           | Baseline    | Persistence                | 8 772  | 0,4908     | **0,4011** | 0,4907      | 0,5504       | **0,2872**       |
| +12 giờ               | A+B (50/50) | Linear Regression          | 8 772  | 0,5421     | 0,3611     | 0,5298      | **0,7304**   | 0,0160           |
| +12 giờ               | A+B (50/50) | **Random Forest**          | 8 772  | 0,5598     | 0,3552     | 0,5476      | 0,6883       | 0,0213           |
| +12 giờ               | A+B (50/50) | HistGradientBoosting       | 8 772  | **0,5709** | 0,3624     | **0,5597**  | 0,6854       | 0,0213           |
| **+24 giờ (1 ngày)**  | Baseline    | Persistence                | 8 760  | 0,5108     | **0,3934** | 0,5105      | 0,5836       | **0,1872**       |
| +24 giờ (1 ngày)      | A+B (50/50) | Linear Regression          | 8 760  | 0,5318     | 0,3374     | 0,5155      | **0,7545**   | 0,0160           |
| +24 giờ (1 ngày)      | A+B (50/50) | **Random Forest**          | 8 760  | 0,5317     | 0,3351     | 0,5177      | 0,6757       | 0,0160           |
| +24 giờ (1 ngày)      | A+B (50/50) | HistGradientBoosting       | 8 760  | **0,5365** | 0,3395     | **0,5256**  | 0,6537       | 0,0160           |
| **+42 giờ**           | Baseline    | Persistence                | 8 742  | 0,4094     | 0,2885     | 0,4089      | 0,4739       | **0,0909**       |
| +42 giờ               | A+B (50/50) | Linear Regression          | 8 742  | **0,5006** | **0,3073** | 0,4821      | **0,7359**   | 0,0000           |
| +42 giờ               | A+B (50/50) | **Random Forest**          | 8 742  | 0,4898     | 0,3040     | 0,4769      | 0,6450       | 0,0000           |
| +42 giờ               | A+B (50/50) | HistGradientBoosting       | 8 742  | 0,4947     | 0,3070     | **0,4822**  | 0,6350       | 0,0000           |
| **+48 giờ (2 ngày)**  | Baseline    | Persistence                | 8 736  | 0,4364     | **0,3176** | 0,4359      | 0,4965       | **0,1390**       |
| +48 giờ (2 ngày)      | A           | Linear Regression          | 8 736  | **0,4736** | 0,2928     | 0,4531      | **0,6923**   | 0,0107           |
| +48 giờ (2 ngày)      | A           | **Random Forest**          | 8 736  | 0,4726     | 0,3034     | **0,4642**  | 0,5620       | 0,0267           |
| +48 giờ (2 ngày)      | A           | HistGradientBoosting       | 8 736  | 0,4661     | 0,3064     | 0,4584      | 0,5478       | 0,0481           |
| **+72 giờ (3 ngày)**  | Baseline    | Persistence                | 8 712  | 0,4069     | 0,2861     | 0,4064      | 0,4577       | **0,1022**       |
| +72 giờ (3 ngày)      | A           | Linear Regression          | 8 712  | 0,4478     | 0,2733     | 0,4295      | **0,6282**   | 0,0000           |
| +72 giờ (3 ngày)      | A           | **Random Forest**          | 8 712  | **0,4545** | 0,2901     | **0,4466**  | 0,5095       | 0,0215           |
| +72 giờ (3 ngày)      | A           | HistGradientBoosting       | 8 712  | 0,4472     | **0,3008** | 0,4409      | 0,4619       | 0,0753           |
| **+120 giờ (5 ngày)** | Baseline    | Persistence                | 8 664  | 0,3936     | 0,2636     | 0,3930      | **0,4101**   | **0,0430**       |
| +120 giờ (5 ngày)     | Ngày 4–7    | **Hệ thống (Climatology)** | 8 664  | **0,4440** | **0,2696** | **0,4308**  | 0,3556       | 0,0000           |
| **+168 giờ (7 ngày)** | Baseline    | Persistence                | 8 616  | 0,3742     | 0,2476     | 0,3736      | **0,4139**   | **0,0546**       |
| +168 giờ (7 ngày)     | Ngày 4–7    | **Hệ thống (Climatology)** | 8 616  | **0,4424** | **0,2679** | **0,4289**  | 0,3470       | 0,0000           |

### 5.3.2. Biến thiên độ chính xác từ 1 giờ đến 7 ngày

![Xu hướng Accuracy và Macro-F1 từ 1 giờ đến 7 ngày](figures/tv4_horizon_curves.png)

Các nhận xét chính từ bảng kết quả và biểu đồ:

1. **Hiệu năng suy giảm mượt theo chân trời dự báo:** Với mô hình chính **Random Forest**, Accuracy đạt cao nhất ở **`+1h` (`75,82 %`, Recall lớp Xấu đạt `85,98 %`)** nhờ quán tính tự tương quan mạnh ($r_{+1\text{h}} = 0{,}887$), sau đó giảm dần xuống `59,54 %` ở `+6h`, `53,17 %` ở `+24h`, `48,98 %` ở `+42h` và `45,45 %` ở `+72h`. Từ ngày 4–7 (`+120h`, `+168h`), chuyển sang _Climatology_ vẫn giữ Accuracy ổn định ở mức `44,24 % – 44,40 %`, vượt rõ rệt _Persistence_ (`37,42 % – 39,36 %`).
2. **So sánh các mô hình học máy:** Random Forest vượt Linear Regression về Accuracy và Weighted-F1 ở hầu hết các mốc trọng điểm (`+1h`: `75,82 %` vs `73,19 %`; `+12h`: `55,98 %` vs `54,21 %`; `+72h`: `45,45 %` vs `44,78 %`). HistGradientBoosting nhỉnh hơn RF khoảng `1 %` Accuracy trong dải `+3h – +12h`, nhưng tới `+48h – +72h` thì **Random Forest lại dẫn đầu** (tương đồng với kết quả MAE/RMSE ở Chương 4). Đáng chú ý, Linear Regression có Recall lớp _Xấu_ cao hơn một chút ở tầm trung nhưng Weighted-F1 thấp hơn do hay báo quá mức từ _Kém_ lên _Xấu_.
3. **Lý giải hiện tượng Macro-F1 của _Persistence_ cao hơn mô hình ML ở tầm ngắn (`+1h – +24h`):** Dù thua rõ rệt về Accuracy và Weighted-F1 từ `+3h` trở đi, _Persistence_ giữ nguyên phương sai dữ liệu gốc nên vẫn thỉnh thoảng khớp được các giờ cực biên (_Tốt_ và _Rất xấu_). Ngược lại, mọi mô hình hồi quy tối ưu sai số trung bình (MSE/MAE) đều có xu hướng kéo dự báo về gần kỳ vọng điều kiện (_regression to the mean_), làm giảm mạnh số lần đoán vào 2 lớp siêu hiếm (mỗi lớp chỉ chiếm ~2,1–2,4 % tập test). Từ mốc **`+42h` trở đi** (và ở `+72h`, `+120h`, `+168h`), các mô hình học máy và hệ thống _Climatology_ vượt _Persistence_ trên **cả Accuracy, Weighted-F1 lẫn Macro-F1**.

## 5.4. Phân tích ma trận nhầm lẫn và các lỗi sai phổ biến

Dưới đây là 4 ma trận nhầm lẫn đại diện của mô hình chính **Random Forest** (và _Climatology_ cho ngày 7) ở các mốc ngắn hạn (`+1h`), 1 ngày (`+24h`), ranh giới mô hình học máy 3 ngày (`+72h`) và 7 ngày (`+168h`):

![Ma trận nhầm lẫn mốc +1h](figures/cm_y_pred_rf_1h.png)

![Ma trận nhầm lẫn mốc +24h](figures/cm_y_pred_rf_24h.png)

![Ma trận nhầm lẫn mốc +72h](figures/cm_y_pred_rf_72h.png)

![Ma trận nhầm lẫn mốc +168h (Climatology)](figures/cm_y_pred_rf_168h.png)

Tổng hợp độ chính xác **trong biên sai lệch tối đa ±1 mức** (_Within-1-Level Accuracy_) và khả năng giữ cảnh báo cho lớp **Rất xấu** của mô hình chính:

| Mốc dự báo                 | Đúng chính xác (Accuracy) | Lệch đúng 1 mức liền kề | **Đúng hoặc lệch ≤ 1 mức** | Giờ _Rất xấu_ vẫn nằm trong vùng cảnh báo (_Xấu + Rất xấu_) |
| -------------------------- | ------------------------- | ----------------------- | -------------------------- | ----------------------------------------------------------- |
| **+1 giờ** (RF A+B)        | 75,82 % (`6 659 / 8 783`) | 23,14 % (`2 032`)       | **98,95 %**                | **100,00 %** (`188 / 188`: 72 Rất xấu + 116 Xấu)            |
| **+24 giờ** (RF A+B)       | 53,17 % (`4 658 / 8 760`) | 41,85 % (`3 666`)       | **95,02 %**                | **97,33 %** (`182 / 187`: 3 Rất xấu + 179 Xấu)              |
| **+72 giờ** (RF A)         | 45,45 % (`3 960 / 8 712`) | 45,44 % (`3 959`)       | **90,90 %**                | **81,18 %** (`151 / 186`: 4 Rất xấu + 147 Xấu)              |
| **+168 giờ** (Climatology) | 44,24 % (`3 812 / 8 616`) | 44,67 % (`3 849`)       | **88,92 %**                | **66,67 %** (`122 / 183`: 0 Rất xấu + 122 Xấu)              |

**Các phân tích trọng tâm từ ma trận nhầm lẫn:**

1. **Đa số tuyệt đối lỗi sai nằm sát đường chéo chính (nhầm lớp liền kề):** Tại `+1h`, có tới **`2 032 / 2 124` lỗi (`95,67 %`)** chỉ lệch đúng 1 bậc (_Trung bình ↔ Kém_ hoặc _Kém ↔ Xấu_); tỷ lệ lệch từ 2 bậc trở lên chỉ là `1,05 %` (`92 / 8 783` giờ). Ngay cả ở `+24h` và `+72h`, tỷ lệ dự đoán đúng hoặc chỉ lệch tối đa 1 bậc vẫn đạt **`95,02 %`** và **`90,90 %`**. Nguyên nhân chính là nhiều giờ có PM2.5 dao động sát biên breakpoint (`35,4` và `55,4 µg/m³`), nơi sai số hồi quy chỉ 1–2 µg/m³ đã làm đổi nhãn lớp.
2. **Hiện tượng co về lớp giữa và hụt đỉnh ở 2 lớp biên (_Tốt_, _Rất xấu_):** Từ mốc `+24h` trở đi, cột dự đoán lớp _Tốt_ bằng `0` (`0 / 214` giờ _Tốt_ thực tế) và lớp _Rất xấu_ giảm mạnh (`3 / 187` ở `+24h`, `4 / 186` ở `+72h`). Ở mốc `+168h` (_Climatology_), cả hai cột _Tốt_ và _Rất xấu_ đều bằng `0` vì trung vị theo `(tháng, giờ)` tại Hà Nội luôn nằm trong khoảng `12,1 – 150,4 µg/m³`. Điều này phản ánh đúng bản chất làm mịn đỉnh của các mô hình hồi quy trên chuỗi dữ liệu mất cân bằng lớp.
3. **Ý nghĩa ứng dụng thực tế và hướng cải tiến:** Điểm rất tích cực cho bài toán cảnh báo sức khỏe là tuy Recall chính xác của lớp _Rất xấu_ giảm ở tầm xa, nhưng **không có giờ _Rất xấu_ nào bị báo nhầm thành _Tốt_ ở bất kỳ mốc nào** — cụ thể **`100 %` ở `+1h`** và **`97,33 %` ở `+24h`** số giờ _Rất xấu_ vẫn được hệ thống đẩy vào vùng cảnh báo nguy hiểm (_Xấu_ hoặc _Rất xấu_). Tuy nhiên, vì bỏ sót đỉnh ô nhiễm nghiêm trọng (False Negative) rủi ro hơn báo nhầm nhẹ (False Positive), hướng cải tiến tiếp theo là gán trọng số mẫu (_sample weight_) cao hơn cho các giờ PM2.5 $> 150\text{ µg/m}^3$ khi huấn luyện hoặc kết hợp _Quantile Regression_ (dự báo cận trên P75/P90) cho cảnh báo sớm.

---

**Tài liệu tham khảo, mã nguồn và thư viện sử dụng trong Chương 5:**

- U.S. Environmental Protection Agency (US EPA), _Technical Assistance Document for the Reporting of Daily Air Quality – the Air Quality Index (AQI)_.
- Mã nguồn của TV4: `src/aqi.py`, `tests/test_aqi.py` (7/7 bài kiểm thử tự động đạt), xuất bảng số liệu `bao_cao/figures/tv4_metrics_by_horizon.csv` và các biểu đồ `bao_cao/figures/tv4_*.png`, `cm_*.png`.
- Thư viện Python sử dụng: `numpy`, `pandas`, `scikit-learn` (`accuracy_score`, `f1_score`, `confusion_matrix`, `classification_report`), `matplotlib`, `seaborn`.
- Nguồn dữ liệu dự báo thời tiết Cách B (khi đánh giá 1–42 giờ): _Weather data by Open-Meteo.com_ (giấy phép CC BY 4.0).
