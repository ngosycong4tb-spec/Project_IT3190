# Chương 4. Phân tích dữ liệu khám phá (EDA) và Phương pháp hồi quy dự đoán PM2.5

## 4.1. Phân tích dữ liệu khám phá (EDA)

Phân tích được thực hiện trên bảng dữ liệu sạch `data/processed/hourly_clean.csv` do bước tiền xử lý (Chương 3) sinh ra, gồm **42 816 giờ** liên tục tại trung tâm Hà Nội từ `13/01/2022 07:00` đến `02/12/2026 06:00` (giờ Hà Nội, đã loại bỏ 144 bản ghi `interim` ở cuối bảng thời tiết). Toàn bộ mã nguồn EDA được lưu trong `notebooks/eda_pm25.ipynb`.

### 4.1.1. Phân bố nồng độ PM2.5

Trên `42 814` giờ có giá trị PM2.5 hợp lệ (chỉ thiếu 2 giờ ngày 01/07/2022), các thống kê mô tả chính như sau:

| Chỉ số | Giá trị (µg/m³) | Nhận xét |
|---|---|---|
| Trung bình (Mean) | 49,75 | Lớn hơn trung vị hơn 10 µg/m³ |
| Độ lệch chuẩn (Std) | 38,22 | Biến động lớn theo mùa và đợt ô nhiễm |
| Nhỏ nhất (Min) | 1,00 | Không có giá trị âm bất thường |
| Q25 / Trung vị (Q50) / Q75 | 26,45 / 39,25 / 59,00 | 50% số giờ nằm trong khoảng 26,5 – 59,0 |
| Phân vị 95% (P95) / 99% (P99) | 124,33 / 197,00 | Đuôi phải kéo dài |
| Lớn nhất (Max) | 457,00 | Có 305 giờ gắn cờ đỉnh nhọn (`pm25_spike_flag`) |
| Độ lệch (Skewness) | 2,72 | **Lệch phải mạnh** |

![Phân bố nồng độ PM2.5 theo giờ tại Hà Nội (2022–2026)](figures/tv3_eda_phan_bo_pm25.png)

**Hệ quả cho bài toán hồi quy:** Vì phân bố lệch phải mạnh và có đuôi cực trị dài, sai số bình phương trung bình (**RMSE**) sẽ luôn lớn hơn đáng kể so với sai số tuyệt đối trung bình (**MAE**). Đồng thời, các mô hình hồi quy có xu hướng kéo dự đoán về gần giá trị trung bình nên sẽ khó dự báo sát các đỉnh cực đoan (> 150 µg/m³).

### 4.1.2. Xu hướng theo tháng và mùa

Nồng độ PM2.5 tại Hà Nội thể hiện tính mùa vụ lặp lại rất đều qua cả 5 năm quan sát:

| Mùa (miền Bắc) | Số giờ | Trung bình (µg/m³) | Trung vị (µg/m³) | Độ lệch chuẩn | Max |
|---|---|---|---|---|---|
| Đông (T12–T2) | 9 816 | **69,15** | 56,00 | 44,29 | 417,0 |
| Xuân (T3–T5) | 11 040 | 49,88 | 42,00 | 32,37 | 457,0 |
| Hạ (T6–T8) | 11 038 | **31,68** | 28,00 | 18,71 | 270,0 |
| Thu (T9–T11) | 10 920 | 50,44 | 38,92 | 43,37 | 446,0 |

![Diễn biến PM2.5 theo tuần và phân bố theo 12 tháng tại Hà Nội](figures/tv3_eda_theo_thang_mua.png)

PM2.5 trung bình **mùa Đông cao gấp 2,18 lần mùa Hạ**, với đỉnh rơi vào tháng 12 – tháng 1 (không khí lạnh khô, nghịch nhiệt, áp cao lục địa gây lặng gió) và đáy vào tháng 7 – tháng 8 (gió mùa Tây Nam và mưa rửa trôi bụi). Do tính mùa vụ mạnh, tập kiểm tra của nhóm được thiết kế kéo dài trọn 1 năm (`12/2025 – 12/2026`) để bao phủ đủ cả 4 mùa.

### 4.1.3. Xu hướng theo giờ trong ngày và thứ trong tuần

![Biến thiên PM2.5 theo giờ trong ngày và theo thứ trong tuần](figures/tv3_eda_theo_gio_va_thu.png)

- **Chu kỳ ngày (24 giờ):** PM2.5 xuất hiện hai đỉnh vào sáng sớm (06–09 giờ) và buổi tối (20–22 giờ), và giảm xuống đáy vào buổi chiều (14–16 giờ). Nguyên nhân vật lý là ban ngày bức xạ mặt trời làm lớp biên khí quyển mở rộng, tăng đối lưu và khuếch tán bụi lên cao; ban đêm nhiệt độ mặt đất hạ nhanh tạo hiện tượng nghịch nhiệt giữ bụi sát mặt đất, kết hợp giờ cao điểm giao thông.
- **Chu kỳ tuần:** Chênh lệch PM2.5 giữa ngày làm việc (T2–T6) và cuối tuần (T7–CN) khá nhỏ — phản ánh đặc thù của số liệu mô hình quy mô lưới (CAMS/SILAM) vốn ít nhạy với biến động giao thông cục bộ hơn so với trạm đo ven đường.

### 4.1.4. Tương quan với các chất ô nhiễm khác và yếu tố khí tượng

| Biến | Hệ số Pearson ($r$) | Hệ số Spearman ($\rho$) | Nhận xét |
|---|---|---|---|
| `pm10` | +0,721 | **+0,954** | Tương quan cực mạnh; $\rho \gg r$ cho thấy quan hệ phi tuyến / có cực trị |
| `pres` | +0,338 | +0,356 | Áp suất cao (áp cao mùa đông) đi kèm tích tụ bụi |
| `no2` | +0,259 | +0,210 | Nguồn phát thải đốt nhiên liệu / giao thông đồng biến |
| `so2` | +0,162 | +0,190 | Tương quan dương nhẹ |
| `clouds`, `o3`, `solar_rad`, `temp`, `wind_spd` | âm | âm | Nhiệt độ cao, gió mạnh, bức xạ mạnh giúp phân tán bụi |

![Ma trận tương quan Pearson giữa PM2.5, các chất khí và thời tiết](figures/tv3_eda_tuong_quan.png)

![Quan hệ phi tuyến giữa PM2.5 và 4 biến khí tượng chính](figures/tv3_eda_thoi_tiet_pm25.png)

Sự chênh lệch lớn giữa Pearson và Spearman (nhất là ở `pm10`) cùng đường xu hướng cong ở các biến thời tiết là cơ sở thực nghiệm để kỳ vọng các mô hình phi tuyến dạng cây (**Rừng ngẫu nhiên**, **Gradient Boosting**) sẽ hoạt động tốt hơn mô hình tuyến tính.

### 4.1.5. Phân tích tự tương quan (ACF và PACF)

![Hàm tự tương quan (ACF) và tự tương quan riêng phần (PACF) của PM2.5](figures/tv3_eda_acf_pacf.png)

Hệ số tự tương quan (ACF) của chuỗi PM2.5 tại các mốc quan trọng:

| Độ trễ (giờ) | +1h | +3h | +6h | +12h | **+24h** | +42h | +48h | +72h | +120h | +168h |
|---|---|---|---|---|---|---|---|---|---|---|
| Hệ số ACF ($r$) | **0,8873** | 0,7728 | 0,6480 | 0,5346 | **0,6183** | 0,3964 | 0,4866 | 0,4052 | 0,3193 | 0,2725 |

- **Quán tính ngắn hạn rất mạnh:** Tại `lag +1h`, $r = 0{,}8873$, đảm bảo độ chính xác cao cho dự báo ngắn hạn.
- **Chu kỳ 24 giờ rõ rệt:** Hệ số giảm xuống `0,5346` ở `+12h` nhưng **bật tăng lên `0,6183` tại `+24h`** và tiếp tục nổi đỉnh tại các bội số 24 (`48h`, `72h`).
- **Suy giảm ở tầm xa:** Quá 72 giờ (`+120h`, `+168h`), tự tương quan giảm xuống dưới `0,32` — củng cố quyết định của nhóm chỉ dùng mô hình học máy tới 72 giờ và chuyển sang mức thường gặp theo mùa (`climatology`) cho ngày 4–7.

---

## 4.2. Phương pháp hồi quy dự đoán PM2.5

### 4.2.1. Chiến lược dự báo đa mốc và quy tắc chống rò rỉ

Nhóm áp dụng chiến lược **dự báo trực tiếp (Direct Multi-Horizon Forecasting)**: huấn luyện **một mô hình riêng cho từng chân trời dự báo $h$** (tổng cộng 72 mô hình cho Cách A và 42 mô hình cho Cách B khi triển khai đầy đủ). Qua thử nghiệm tiền xử lý (Chương 3), chiến lược này vượt trội hơn việc gom tất cả mốc vào một mô hình duy nhất có cột `horizon`.

Phương án dự báo 7 ngày (168 giờ) được nhóm thống nhất:

| Khoảng dự báo | Phương án áp dụng | Số đặc trưng |
|---|---|---|
| 1 – 42 giờ | Trung bình **50/50** giữa **Cách A** (chỉ quan sát đến $t$) và **Cách B** (thêm dự báo thời tiết Open-Meteo phát ra trước $t$: `_d1` khi $h \le 18$, `_d2` khi $18 < h \le 42$) | A: 53 đặc trưng; B: 62 đặc trưng |
| 43 – 72 giờ | Chỉ dùng **Cách A** (không còn bản tin dự báo thời tiết phát đủ sớm) | 53 đặc trưng |
| 73 – 168 giờ (ngày 4–7) | **Climatology** — trung vị PM2.5 theo `(tháng, giờ Hà Nội)` tính riêng trên tập train | Tra bảng `climatology.csv` |

**Chia tập theo thứ tự thời gian (không trộn ngẫu nhiên, có vùng đệm ở ranh giới để tránh rò rỉ nhãn):**

- **Train:** đến hết `31/05/2025` (Cách A từ `01/2022`, Cách B từ `20/01/2024`).
- **Validation:** `01/06/2025 – 30/11/2025` (6 tháng, dùng để tinh chỉnh siêu tham số và kiểm soát overfitting).
- **Test:** `01/12/2025 – 01/12/2026` (trọn 1 năm, giữ độc lập hoàn toàn đến bước đánh giá cuối cùng; tập Test của Cách A và Cách B căn chỉnh khớp nhau 100% ở mọi mốc $h \le 42$).

### 4.2.2. Các mô hình so sánh

1. **Persistence (Baseline ngây thơ):** Dự báo $\hat{y}_{t+h} = y_t$ (`pm25_lag0`). Đây là ngưỡng tối thiểu để chứng minh mô hình học máy thật sự học được xu hướng thay vì chỉ lặp lại hiện tại.
2. **Climatology (Trung bình theo mùa):** Dự báo bằng trung vị lịch sử của cùng `(tháng, giờ Hà Nội)` trên tập train (`climatology.csv`).
3. **Hồi quy tuyến tính (Linear Regression — Baseline bắt buộc):**
   $$\hat{y} = w_0 + \sum_{j=1}^{p} w_j x_j$$
   Được cài đặt bằng `make_pipeline(StandardScaler(), LinearRegression())` để bộ chuẩn hóa chỉ `fit` trên tập train. Vì mô hình tuyến tính có thể sinh giá trị âm ở các giờ không khí rất sạch, đầu ra được chặn dưới tại `0` (`np.clip(pred, 0, None)`) và ghi nhận số lượng dự đoán âm trước khi chặn.
4. **Rừng ngẫu nhiên (Random Forest Regressor — Mô hình chính):** Tập hợp $B = 150$ cây quyết định độc lập huấn luyện trên các mẫu bootstrap và tập con đặc trưng ngẫu nhiên (`max_features`), lấy trung bình đầu ra:
   $$\hat{y}(\mathbf{x}) = \frac{1}{B} \sum_{b=1}^{B} T_b(\mathbf{x})$$
   Mô hình xử lý tốt quan hệ phi tuyến, tương tác biến khí tượng – ô nhiễm, không nhạy cảm với thang đo và cung cấp độ quan trọng đặc trưng (*Feature Importance*).
5. **HistGradientBoostingRegressor (Mô hình mở rộng):** Thuật toán tăng cường độ dốc dựa trên histogram (cùng họ LightGBM trong `scikit-learn`), được thử nghiệm thêm theo gợi ý ở bước tiền xử lý nhằm so sánh hiệu năng và thời gian huấn luyện với Rừng ngẫu nhiên.

### 4.2.3. Các độ đo đánh giá

Với $n$ mẫu trên tập kiểm tra, giá trị thực $y_i$, giá trị dự đoán $\hat{y}_i$ và trung bình thực tế $\bar{y}$:

$$\text{MAE} = \frac{1}{n}\sum_{i=1}^{n}|y_i - \hat{y}_i|, \qquad \text{RMSE} = \sqrt{\frac{1}{n}\sum_{i=1}^{n}(y_i - \hat{y}_i)^2}, \qquad R^2 = 1 - \frac{\sum_{i=1}^{n}(y_i - \hat{y}_i)^2}{\sum_{i=1}^{n}(y_i - \bar{y})^2}$$

- **MAE (µg/m³):** Sai số tuyệt đối trung bình, trực quan và ít bị kéo lệch bởi ngoại lai.
- **RMSE (µg/m³):** Phạt nặng các sai số lớn ở đỉnh ô nhiễm cao.
- **$R^2$:** Tỷ lệ phương sai của PM2.5 mà mô hình giải thích được so với việc luôn dự đoán bằng giá trị trung bình $\bar{y}$ ($R^2$ càng gần 1 càng tốt; $R^2 < 0$ nghĩa là kém hơn đoán trung bình).

### 4.2.4. Tinh chỉnh siêu tham số Rừng ngẫu nhiên trên tập Validation

Để tránh hiện tượng học vẹt (*overfitting*) vốn hay gặp ở cây quyết định sâu trên dữ liệu chuỗi thời gian, nhóm thử 6 bộ siêu tham số tại mốc đại diện `+24h` (Cách A) và chấm điểm trên tập **Validation** (không sử dụng tập Test):

| `max_depth` | `min_samples_leaf` | `max_features` | Train MAE | **Val MAE** | Val RMSE | Val $R^2$ |
|---|---|---|---|---|---|---|
| **10** | **10** | **0,5** | 14,69 | **14,31** | 22,04 | 0,2214 |
| 16 | 20 | 0,5 | 13,65 | 14,35 | 22,14 | 0,2146 |
| None | 20 | 0,5 | 13,55 | 14,39 | 22,19 | 0,2105 |
| 16 | 10 | `sqrt` | 12,87 | 14,42 | **21,94** | **0,2281** |
| 16 | 10 | 0,5 | 11,45 | 14,51 | 22,31 | 0,2024 |
| 22 | 10 | 0,5 | 10,99 | 14,53 | 22,29 | 0,2033 |

**Nhận xét:** Khi tăng độ sâu từ `10` lên `22`, `Train MAE` giảm mạnh từ `14,69` xuống `10,99` nhưng `Val MAE` lại tăng từ `14,31` lên `14,53` — dấu hiệu overfitting rõ rệt. Do đó, nhóm chọn cấu hình **`max_depth=10, min_samples_leaf=10, max_features=0.5, n_estimators=150`** cho toàn bộ thí nghiệm đánh giá Rừng ngẫu nhiên.

---

## 4.3. Kết quả dự đoán PM2.5 trên tập kiểm tra

Toàn bộ kết quả dưới đây được chạy từ script `src/train_regression.py` trên tập kiểm tra **01/12/2025 – 01/12/2026** (~8 700 giờ/mốc).

### 4.3.1. Bảng tổng hợp hiệu năng từ +1 giờ đến +7 ngày (168 giờ)

| Chân trời | Mô hình | Chế độ | Test MAE (µg/m³) | Test RMSE (µg/m³) | Test $R^2$ |
|---|---|---|---|---|---|
| **+1h** | Persistence | Baseline | 9,31 | 16,80 | 0,7471 |
| +1h | Climatology | Baseline | 21,38 | 31,89 | 0,0883 |
| +1h | Linear Regression | A+B (50/50) | 9,21 | 15,18 | 0,7935 |
| +1h | **Random Forest** | A+B (50/50) | **8,86** | **15,04** | **0,7972** |
| +1h | HistGradientBoosting | A+B (50/50) | **8,85** | 15,05 | 0,7968 |
| **+3h** | Persistence | Baseline | 13,88 | 21,89 | 0,5696 |
| +3h | Linear Regression | A+B (50/50) | 13,01 | 19,30 | 0,6655 |
| +3h | **Random Forest** | A+B (50/50) | 12,35 | 18,81 | 0,6823 |
| +3h | HistGradientBoosting | A+B (50/50) | **12,00** | **18,57** | **0,6903** |
| **+6h** | Persistence | Baseline | 17,11 | 26,39 | 0,3743 |
| +6h | Linear Regression | A+B (50/50) | 14,94 | 21,82 | 0,5724 |
| +6h | **Random Forest** | A+B (50/50) | 14,38 | 21,57 | 0,5820 |
| +6h | HistGradientBoosting | A+B (50/50) | **14,03** | **21,26** | **0,5940** |
| **+12h** | Persistence | Baseline | 20,87 | 31,24 | 0,1235 |
| +12h | Linear Regression | A+B (50/50) | 16,58 | 23,96 | 0,4843 |
| +12h | **Random Forest** | A+B (50/50) | 16,02 | 23,70 | 0,4955 |
| +12h | HistGradientBoosting | A+B (50/50) | **15,72** | **23,25** | **0,5143** |
| **+24h** | Persistence | Baseline | 20,23 | 30,77 | 0,1467 |
| +24h | Climatology | Baseline | 21,34 | 31,85 | 0,0855 |
| +24h | Linear Regression | A+B (50/50) | 17,17 | 24,71 | 0,4495 |
| +24h | **Random Forest** | A+B (50/50) | 16,62 | **24,52** | **0,4581** |
| +24h | HistGradientBoosting | A+B (50/50) | **16,51** | 24,67 | 0,4515 |
| **+42h** | Persistence | Baseline | 25,18 | 36,53 | −0,2031 |
| +42h | Linear Regression | A+B (50/50) | 18,70 | **26,31** | **0,3758** |
| +42h | **Random Forest** | A+B (50/50) | **18,19** | 26,51 | 0,3666 |
| +42h | HistGradientBoosting | A+B (50/50) | 18,39 | 26,77 | 0,3542 |
| **+48h** | Persistence | Baseline | 24,07 | 35,36 | −0,1267 |
| +48h | Linear Regression | A | 19,76 | **27,40** | **0,3238** |
| +48h | **Random Forest** | A | **19,05** | 27,66 | 0,3106 |
| +48h | HistGradientBoosting | A | 19,40 | 28,29 | 0,2791 |
| **+72h** | Persistence | Baseline | 26,04 | 37,94 | −0,2966 |
| +72h | Climatology | Baseline | 21,35 | 31,88 | 0,0846 |
| +72h | Linear Regression | A | 20,58 | **28,41** | **0,2732** |
| +72h | **Random Forest** | A | **19,95** | 28,67 | 0,2598 |
| +72h | HistGradientBoosting | A | 20,68 | 30,60 | 0,1564 |
| **+120h** | Persistence / **Climatology** | Baseline | 27,30 / **21,29** | 40,14 / **31,86** | −0,4598 / **0,0805** |
| **+168h** | Persistence / **Climatology** | Baseline | 27,89 / **21,18** | 40,45 / **31,75** | −0,5030 / **0,0741** |

![Biến thiên MAE, RMSE và R² theo chân trời dự báo (1h – 168h)](figures/tv3_metrics_by_horizon.png)

**Các phát hiện chính từ bảng kết quả:**

1. **Vượt trội các mốc chuẩn cơ sở:** Cả ba mô hình học máy đều vượt xa `Persistence` và `Climatology` ở toàn bộ dải 1–72 giờ. Từ mốc `+42h` trở đi, `Persistence` cho $R^2 < 0$ (tệ hơn đoán trung bình), trong khi Rừng ngẫu nhiên vẫn duy trì MAE dưới 20 µg/m³ đến tận `+72h`.
2. **Rừng ngẫu nhiên (mô hình chính) vượt Hồi quy tuyến tính (baseline) về MAE ở mọi chân trời:** Giảm MAE ổn định từ 0,35 đến 0,71 µg/m³ so với Hồi quy tuyến tính. Hơn nữa, Hồi quy tuyến tính vẫn thỉnh thoảng sinh giá trị âm trước khi chặn dưới (nhiều nhất là 46 giờ ở `+6h` và 36 giờ ở `+12h` Cách B), còn Rừng ngẫu nhiên luôn cho đầu ra dương hợp lệ.
3. **So sánh Rừng ngẫu nhiên với HistGradientBoosting:** Ở tầm ngắn (`+3h` đến `+12h`), HistGradientBoosting nhỉnh hơn khoảng 0,3 µg/m³ về MAE; nhưng từ `+42h` đến `+72h`, **Rừng ngẫu nhiên đã tinh chỉnh (`max_depth=10`) lại ổn định và vượt trội hơn hẳn** (`+72h`: MAE `19,95` và $R^2 = 0{,}2598$ so với `20,68` và $R^2 = 0{,}1564$ của HistGradientBoosting chưa tinh chỉnh, vốn có xu hướng overfit ở chân trời xa).

### 4.3.2. Hiệu quả của dự báo thời tiết: So sánh Cách A, Cách B và Kết hợp 50/50

Bảng đối chiếu **Test MAE (µg/m³)** của mô hình chính **Rừng ngẫu nhiên** trên cùng tập kiểm tra (01/12/2025 – 01/12/2026):

| Chân trời | Cách A (chỉ quan sát) | Cách B (thêm dự báo Open-Meteo) | **Kết hợp 50/50 (A+B)** |
|---|---|---|---|
| +1h | **8,86** | 9,02 | **8,86** |
| +6h | 14,53 | 14,61 | **14,38** |
| +12h | 16,30 | 16,19 | **16,02** |
| +24h | 17,05 | 16,78 | **16,62** |
| +42h | 18,92 | **18,15** | 18,19 |

![So sánh Cách A, Cách B và Kết hợp 50/50 theo chân trời 1h – 42h](figures/tv3_compare_A_vs_B.png)

- Ở tầm rất ngắn (`+1h – +6h`), Cách A hơi tốt hơn Cách B vì có chuỗi huấn luyện dài hơn (~3,5 năm từ 01/2022 so với ~1,4 năm từ 01/2024 của Cách B), trong khi quán tính PM2.5 hiện tại vẫn đang chi phối.
- Từ `+12h` đến `+42h`, **Cách B vượt rõ rệt Cách A** (giảm tới 0,77 µg/m³ tại `+42h`), chứng tỏ thông tin dự báo thời tiết tương lai giúp mô hình nhận biết sớm các thay đổi gió, áp suất và mây.
- **Kết hợp 50/50 (A+B)** tận dụng được cả lợi thế chuỗi dài của A và tín hiệu thời tiết tương lai của B, đạt sai số thấp nhất ở hầu hết các mốc trong dải `1 – 42h`.

### 4.3.3. Phân tích chuỗi dự đoán thực tế và độ quan trọng đặc trưng

![So sánh chuỗi thực tế và dự đoán 7 ngày mùa đông + Scatter plot tại +1h và +24h](figures/tv3_actual_vs_pred.png)

- Tại `+1h`, đường dự đoán của Rừng ngẫu nhiên bám rất sát biến động thực tế (đám mây điểm tập trung quanh đường lý tưởng $y = x$).
- Tại `+24h`, mô hình vẫn bắt đúng xu hướng tăng/giảm theo ngày nhưng các đỉnh nhọn đột biến (> 200 µg/m³) bị làm mịn thấp xuống — đặc tính tự nhiên của phép lấy trung bình cây khi dự báo xa. Đây cũng là nguyên nhân dẫn tới Recall lớp *Rất xấu* thấp hơn các lớp giữa ở Chương 5.

![Top 15 đặc trưng quan trọng nhất của Rừng ngẫu nhiên ở +1h và +24h](figures/tv3_feature_importance.png)

- Ở **`+1h` (Cách A):** Các đặc trưng trễ ngắn hạn (`pm25_lag0`, `pm25_mean3h`, `pm10_lag0`, `pm25_lag1`) chiếm ưu thế áp đảo — hoàn toàn nhất quán với kết quả ACF/PACF ở mục 4.1.5.
- Ở **`+24h` (Cách A):** Trọng số dịch chuyển sang trung bình trượt (`pm25_mean3h`, `pm25_mean6h`), khí tượng hiện tại (`dewpt_lag0`, `pres_lag0`) và yếu tố mùa (`month_cos`).
- Ở **`+24h` (Cách B):** Các đặc trưng dự báo thời tiết từ Open-Meteo gồm **`fc_clouds`, `fc_wind_spd`, `fc_wind_v`, `fc_pres`** (tô màu đỏ) vươn lên ngay trong nhóm đầu bảng, lý giải trực quan cho sự cải thiện rõ rệt của Cách B ở tầm dự báo 1–2 ngày.

### 4.3.4. Lưu ý và hạn chế

- Dữ liệu huấn luyện và kiểm tra là **số liệu mô hình (CAMS/SILAM do Weatherbit tổng hợp)**, không phải số đo trực tiếp từ trạm quan trắc mặt đất; kết quả phản ánh năng lực dự báo trên trường dữ liệu mô hình này.
- Dữ liệu dự báo thời tiết Cách B chỉ có từ 20/01/2024 nên tập huấn luyện Cách B ngắn hơn Cách A.
- Các mô hình hồi quy truyền thống có xu hướng làm mịn các đỉnh ô nhiễm đột biến ở tầm xa; hướng cải tiến trong tương lai có thể thử hàm mất mát gán trọng số lớn hơn cho các giờ PM2.5 cao hoặc tinh chỉnh thêm siêu tham số cho Gradient Boosting theo từng nhóm chân trời.

---

**Tài liệu tham khảo, mã nguồn và thư viện sử dụng trong Chương 4:**

- Mã nguồn của TV3: `notebooks/eda_pm25.ipynb`, `src/train_regression.py` (kết nối dữ liệu từ `src/preprocess.py` của TV2 và xuất tệp `data/processed/test_predictions.csv` cho `src/aqi.py` của TV4).
- Thư viện Python sử dụng: `pandas`, `numpy`, `scikit-learn` (`LinearRegression`, `StandardScaler`, `RandomForestRegressor`, `HistGradientBoostingRegressor`, `mean_absolute_error`, `mean_squared_error`, `r2_score`), `statsmodels` (`plot_acf`, `plot_pacf`), `matplotlib`, `seaborn`, `joblib`.
- Nguồn dữ liệu thời tiết dự báo cho Cách B: **Weather data by Open-Meteo.com** (giấy phép CC BY 4.0).
