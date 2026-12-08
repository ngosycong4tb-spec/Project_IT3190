# Hướng dẫn làm việc với repo (cả nhóm đọc)

## Nguyên tắc
1. **Không push thẳng lên `main`.** Mọi thay đổi đi qua nhánh riêng và Pull Request (PR).
2. **Mỗi người sở hữu file của mình**, như bảng dưới đây. Nếu cần sửa file của người khác, hãy báo trong nhóm chat trước.
3. **Nhánh ngắn hạn:** mỗi nhánh làm một việc, merge trong vài ngày rồi xoá. Không giữ một nhánh riêng cho cả đồ án.
4. **Không commit `.env`** hay bất kỳ API key nào. Trước khi push, chạy `git grep -i "key="` để kiểm tra.
5. **Không commit `data/processed/`**, vì ai cũng tự sinh lại được bằng `python src/preprocess.py`.

## Ai phụ trách file nào
| Thành viên | File / thư mục | Tên nhánh gợi ý |
|---|---|---|
| TV1 | `src/collect_*.py`, `src/check_*.py`, `data/`, `readme.txt` | `tv1-...` |
| TV2 | `src/preprocess.py`, `tests/test_leakage.py` | `tv2-...` |
| TV3 | `src/train_regression.py`, `notebooks/eda*.ipynb` | `tv3-...` |
| TV4 | `src/aqi.py` | `tv4-...` |
| TV5 | `src/pipeline.py`, `src/app.py` | `tv5-...` |
| Chung | `requirements.txt` (mỗi người chỉ thêm dòng của mình), `bao_cao/` (mỗi người một file) | |

## Lần đầu
```
git clone <url-repo>
cd <ten-repo>
pip install -r requirements.txt
copy .env.example .env        # Windows (macOS/Linux: cp .env.example .env), chỉ TV1 cần điền key
```

Repo ban đầu chỉ có khung thư mục. Mỗi người tự đưa phần của mình lên theo quy trình bên dưới, vào đúng thư mục ở bảng trên. Riêng TV1 cần đưa lên **cả dữ liệu** (`data/*.csv`, `data/raw/`), vì gói trial Weatherbit đã hết hạn và không tải lại được nữa. Thư mục `data/` không bị `.gitignore` chặn, chỉ có `data/processed/` bị bỏ qua.

Ai mở một thư mục đang có sẵn file `.gitkeep` thì cứ để nguyên hoặc xoá đi đều được. File đó chỉ có tác dụng giữ thư mục rỗng trên git.

## Mỗi lần bắt đầu một việc
```
git checkout main
git pull                                  # lấy code mới nhất
git checkout -b tv2-xu-ly-interim         # nhánh mới cho việc này
# ... sửa code ...
git add src/preprocess.py
git commit -m "TV2: bo cac dong interim cua bang thoi tiet"
git push -u origin tv2-xu-ly-interim
```
Sau đó lên GitHub và bấm **Compare & pull request**. Nhờ một người khác xem qua rồi bấm **Merge**, sau đó xoá nhánh.

## Nếu `main` đã thay đổi trong lúc bạn đang làm
```
git checkout main && git pull
git checkout tv2-xu-ly-interim
git merge main            # nếu có conflict: sửa file, rồi git add + git commit
```

## Quy ước commit
Bắt đầu bằng mã thành viên, mô tả ngắn việc đã làm, ví dụ: `TV3: them rung ngau nhien va danh gia MAE/RMSE/R2`.
Ghi rõ ai làm gì giúp nhóm viết phần phân công trong báo cáo, và cũng là bằng chứng đóng góp của từng người.
