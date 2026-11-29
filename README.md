# Phân khúc khách hàng đặt đồ ăn online

Phân khúc khách hàng bằng **K-Prototypes** (K = 3) trên dataset khảo sát **Gen Z Việt Nam** về đặt đồ ăn online (361 người, *Data in Brief* 2023, OSF doi 10.17605/OSF.IO/TEPXB). Kèm web demo bằng Streamlit, đóng vai cửa hàng đồ ăn nhanh giả định **FASTBITE**.

**Demo:** https://phan-khuc-khach-hang.streamlit.app/ (nếu app đang ngủ, bấm đánh thức và chờ khoảng 1 phút)

## Cấu trúc thư mục

```
nien_luan/
├── app.py          # điểm vào web Streamlit
├── views/          # các trang: chủ, sản phẩm, đăng nhập/đăng ký, tài khoản, giỏ hàng, quản trị
├── core/           # nghiệp vụ: db, auth, orders, combos, menu, segmentation, ui, shared
├── data/           # genz_vn.xlsx, menu.csv (57 món), simulated_orders.csv (10.000 đơn mô phỏng)
├── assets/         # logo, ảnh món (assets/products/<mã món>.jpg)
├── scripts/        # mô phỏng đơn, tạo tài khoản test, chuyển dữ liệu sang PostgreSQL, xuất mô hình
├── analysis/       # notebook K-Prototypes, chọn K, so sánh thuật toán, kết quả và biểu đồ
├── docs/           # cach_he_thong_hoat_dong.docx, ly_do_chon_K.docx
└── archive/        # phiên bản cũ, không còn dùng
```

Script trong `scripts/` và `analysis/` chạy từ thư mục gốc, ví dụ `venv\Scripts\python scripts\simulate_orders.py`.

## Chạy trên máy

Yêu cầu Python 3.14 trở lên.

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m streamlit run app.py
```

**Database:** dùng PostgreSQL (Supabase) khi có `DATABASE_URL` hoặc mục `[postgres] url` trong `.streamlit/secrets.toml` (trên Cloud: Settings → Secrets). Không có thì dùng SQLite `users.db`. Tài khoản admin tạo sẵn lần đầu chạy theo mục `[admin]` trong Secrets.

## Dữ liệu và mô hình

- **Thuộc tính số:** Tuổi (Q27) và Thu nhập (Q29) lấy giá trị giữa nhóm; Thái độ = trung bình Q19–Q21, Ý định đặt tiếp = trung bình Q22–Q25 (thang 1–7).
- **Thuộc tính phân loại:** Giới tính, Hôn nhân, Học vấn.
- **K = 3** (xem `analysis/thu_nghiem_vn/` và `docs/ly_do_chon_K.docx`): Sinh viên thu nhập thấp (132), Người đi làm thu nhập khá (155), Khách trung thành (74).

**Xếp nhóm khách trên web:** khách tự điền tuổi, thu nhập, giới tính, hôn nhân, học vấn (đều không bắt buộc, cần ít nhất tuổi hoặc thu nhập). Thái độ suy ra từ sao đánh giá trung bình, Ý định đặt tiếp suy ra từ số đơn trong 30 ngày. Thông tin nào chưa có thì bỏ qua khi tính khoảng cách.

## Chức năng chính

- **Khách hàng:** đăng ký/đăng nhập (giữ đăng nhập 7 ngày bằng cookie), xem món, giỏ hàng, đặt hàng (COD hoặc chuyển khoản), đánh giá 1–5 sao, hủy đơn chờ xác nhận, combo và ưu đãi gợi ý theo nhóm.
- **Combo theo tháng:** từ đơn tháng trước (đơn thật + mô phỏng), mỗi cụm có 2 combo ngày thường và 1 combo cuối tuần theo cỡ đơn phổ biến. Giá bằng giá lẻ giảm 10%, làm tròn xuống đuôi 5.000₫ hoặc 9.000₫. Admin duyệt; chưa duyệt thì dùng 9 combo mặc định.
- **Ưu đãi theo trạng thái khách:** dựa trên việc khách còn đặt trong 30 ngày hay không và sao trung bình, gồm voucher 20k, 30k hoặc 50k.
- **Quản trị:** quản lý đơn hàng, duyệt combo tháng, tạo thử khách mới, tổng quan các cụm, danh sách khách hàng và tài khoản (tải CSV).

## Dữ liệu mẫu (Quản trị → Tạo thử khách mới)

| Tuổi | Thu nhập | Thái độ | Ý định | Giới tính | Hôn nhân | Học vấn | Cụm |
|---|---|---|---|---|---|---|---|
| 20 | Dưới 10 triệu | 4,25 | 4,5 | Nữ | Độc thân | Cao đẳng | Sinh viên thu nhập thấp |
| 27 | 20–30 triệu | 4,0 | 4,25 | Nữ | Đã kết hôn | Đại học | Người đi làm thu nhập khá |
| 24 | 10–20 triệu | 5,75 | 6,0 | Nam | Độc thân | Đại học | Khách trung thành |

## Phân tích (không bắt buộc)

```bash
pip install jupyter matplotlib gower
venv\Scripts\python analysis\compare_clustering.py
```

`compare_clustering.py` so sánh K-Prototypes với K-Means, K-Modes và Hierarchical (K = 2…8). Kết quả ghi vào `analysis/outputs/`, biểu đồ vào `analysis/figures/so_sanh/`.
