# Phân khúc khách hàng đặt đồ ăn online

Phân khúc khách hàng theo **khẩu vị** bằng **K-Means** (K = 7) trên dữ liệu review món ăn của một chuỗi gà rán (món được nhắc trong review Google Maps, gắn tag món). Web demo bằng Streamlit, đóng vai cửa hàng đồ ăn nhanh giả định **FASTBITE**: mỗi tuần random combo theo tag yêu thích của từng cụm.

Phiên bản trước phân cụm trên khảo sát **Gen Z Việt Nam** (K = 3); code còn ở `k_mean/model_genz.py` và `k_mean/analysis/` cho báo cáo.

**Demo:** https://phan-khuc-khach-hang.streamlit.app/ (nếu app đang ngủ, bấm đánh thức và chờ khoảng 1 phút)

## Cấu trúc thư mục

```
nien_luan/
├── app.py                # điểm vào web Streamlit (giữ ở gốc cho Streamlit Cloud)
├── back_end/             # xử lý phía máy chủ, không có giao diện
│   ├── db.py             #   kết nối PostgreSQL (Supabase), tạo bảng, giờ Việt Nam
│   ├── auth.py           #   đăng ký, đăng nhập, phiên, hồ sơ, giỏ hàng
│   ├── orders.py         #   đặt hàng, trạng thái, đánh giá, thống kê
│   ├── menu.py           #   thực đơn, giá, ảnh món
│   └── combos.py         #   combo tuần theo cụm (random, duyệt)
├── front_end/            # giao diện Streamlit
│   ├── ui.py             #   thành phần giao diện dùng chung (thẻ món, combo, footer…)
│   ├── session.py        #   phiên đăng nhập, cookie, xếp cụm cho khách, giỏ hàng
│   ├── assets/           #   logo, ảnh món (front_end/assets/products/<mã món>.jpg)
│   ├── guest/            #   trang khách: home, products, cart, login, register, account
│   └── admin/            #   trang quản trị: dashboard.py
├── k_mean/               # mô hình phân cụm
│   ├── model.py          #   K-Means 7 cụm khẩu vị (app đang dùng)
│   ├── model_genz.py     #   K-Prototypes Gen Z (bản cũ, cho báo cáo)
│   ├── analysis/         #   so sánh K-Means / K-Prototypes, notebook Gen Z, biểu đồ
│   └── scripts/          #   xuất tâm cụm, xuất mô hình Gen Z cũ
├── data/                 # menu.csv (37 món), taste/ (review_items, item_vectors, customers), genz_vn.xlsx (bản cũ)
├── scripts/              # seed_test_accounts.py (tạo tài khoản test)
└── docs/                 # báo cáo niên luận, trích dẫn
```

Mọi script chạy từ thư mục gốc, ví dụ `venv\Scripts\python scripts\seed_test_accounts.py 30` hoặc `venv\Scripts\python k_mean\analysis\compare_clustering.py`.

## Chạy trên máy

Yêu cầu Python 3.14 trở lên.

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m streamlit run app.py
```

**Database:** dùng PostgreSQL (Supabase) khi có `DATABASE_URL` hoặc mục `[postgres] url` trong `.streamlit/secrets.toml` (trên Cloud: Settings → Secrets). Bắt buộc phải có, thiếu thì app báo lỗi khi khởi động. Tài khoản admin tạo sẵn lần đầu chạy theo mục `[admin]` trong Secrets.

## Dữ liệu và mô hình

- **Dữ liệu** (`data/taste/`): mỗi dòng của `review_items.csv` là một món được nhắc trong một review, kèm trọng số khen chê; `item_vectors.csv` là tag của 37 món (loại, nhân, vị, hình thức, mức giá); `customers.csv` là kênh mua của khách (không còn dùng).
- **Đặc trưng:** chỉ dùng món nhắc trong review không chê. Món gom thành 9 nhóm (gà truyền thống, gà cay, burger, cơm, mì Ý, ăn kèm, tráng miệng, nước, combo). Cột số = tỷ lệ % từng nhóm + số món; cột phân loại = nhóm món đi kèm chính.
- **Thuật toán:** K-Means, thuộc tính phân loại đổi sang one-hot. Chọn thay K-Prototypes (K = 6) sau khi so sánh: Silhouette 0,603 so với 0,498, độ ổn định 0,88 so với 0,49 (bảng và biểu đồ trong `k_mean/analysis/so_sanh_kmeans_kprototypes/`).
- **K = 7** trên 206 khách có từ 2 lượt nhắc món: Hội Khoai Giòn (51, gà + món ăn kèm), Hội Hảo Ngọt (37, gà + tráng miệng), Hội Mê Cay (35, gà cay), Hội Gà Rán Chính Hiệu (28, gần như chỉ gọi gà rán), Hội Ăn Thả Ga (20, gọi nhiều món mỗi lần), Hội Mì Ý (18), Hội Burger (17).
- **Tag yêu thích của cụm:** tag có điểm trung bình trong cụm ≥ 1,3 lần mức chung (bỏ tag hình thức, giá và nước uống), vd Hội Mê Cay: vị cay, gà; Hội Hảo Ngọt: tráng miệng, sốt ngọt.

**Xếp nhóm khách trên web:** từ 2 phần món đã đặt thì tính theo đơn hàng; chưa đủ thì theo các nhóm món khách tự chọn trong trang Tài khoản (không bắt buộc, bỏ trống thì chưa có gợi ý riêng).

## Chức năng chính

- **Khách hàng:** đăng ký/đăng nhập (giữ đăng nhập 7 ngày bằng cookie), xem món, giỏ hàng, đặt hàng (COD hoặc chuyển khoản), đánh giá 1–5 sao, hủy đơn chờ xác nhận, combo và ưu đãi gợi ý theo nhóm.
- **Combo theo tuần:** mỗi cụm 2 combo (1 người, 2 người) random từ món hợp khẩu vị cụm, có ít nhất 2 tag yêu thích. Giá bằng giá lẻ giảm 10%, làm tròn xuống đuôi 5.000₫ hoặc 9.000₫. Admin duyệt hoặc random lại; chưa từng duyệt thì dùng 14 combo mặc định.
- **Ưu đãi theo trạng thái khách:** dựa trên việc khách còn đặt trong 30 ngày hay không và sao trung bình, gồm voucher 20k, 30k hoặc 50k.
- **Quản trị:** quản lý đơn hàng, duyệt combo tuần, tạo thử khách mới, tổng quan các cụm, danh sách khách hàng và tài khoản (tải CSV).

## Dữ liệu mẫu (Quản trị → Tạo thử khách mới)

| Khách hay gọi | Cụm |
|---|---|
| Gà rán truyền thống, Tráng miệng | Hội Hảo Ngọt |
| Gà rán truyền thống | Hội Gà Rán Chính Hiệu |
| Gà rán truyền thống, Khoai, gà viên, salad (ăn kèm) | Hội Khoai Giòn |
| Gà cay | Hội Mê Cay |
| Gà rán truyền thống, Mì Ý | Hội Mì Ý |
| Burger | Hội Burger |
| Gà rán truyền thống, Cơm | Hội Ăn Thả Ga |

## Phân tích (không bắt buộc)

```bash
pip install jupyter matplotlib gower
venv\Scripts\python k_mean\analysis\compare_clustering.py
```

`compare_clustering.py` (dataset Gen Z) so sánh K-Prototypes với K-Means, K-Modes và Hierarchical (K = 2…8). Kết quả ghi vào `k_mean/analysis/outputs/`, biểu đồ vào `k_mean/analysis/figures/so_sanh/`.
