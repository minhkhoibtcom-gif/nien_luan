# Phân khúc khách hàng đặt đồ ăn online

Phân khúc khách hàng theo **khẩu vị** bằng **K-Prototypes** (K = 6) trên dữ liệu review món ăn của một chuỗi gà rán (món được nhắc trong review Google Maps, gắn tag món). Web demo bằng Streamlit, đóng vai cửa hàng đồ ăn nhanh giả định **FASTBITE**: mỗi tuần random combo theo tag yêu thích của từng cụm.

Phiên bản trước phân cụm trên khảo sát **Gen Z Việt Nam** (K = 3); code còn ở `core/segmentation_genz.py` và `analysis/` cho báo cáo.

**Demo:** https://phan-khuc-khach-hang.streamlit.app/ (nếu app đang ngủ, bấm đánh thức và chờ khoảng 1 phút)

## Cấu trúc thư mục

```
nien_luan/
├── app.py          # điểm vào web Streamlit
├── views/          # các trang: chủ, sản phẩm, đăng nhập/đăng ký, tài khoản, giỏ hàng, quản trị
├── core/           # nghiệp vụ: db, auth, orders, combos, menu, segmentation (cụm khẩu vị), ui, shared
├── data/           # menu.csv (37 món), taste/ (review_items, item_vectors, customers), genz_vn.xlsx (bản cũ)
├── assets/         # logo, ảnh món (assets/products/<mã món>.jpg)
├── scripts/        # tạo tài khoản test, xuất mô hình Gen Z cũ
├── analysis/       # notebook K-Prototypes, chọn K, so sánh thuật toán, kết quả và biểu đồ
└── docs/           # bao_cao_nien_luan.docx (báo cáo niên luận)
```

Script trong `scripts/` và `analysis/` chạy từ thư mục gốc, ví dụ `venv\Scripts\python scripts\seed_test_accounts.py 30`.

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

- **Dữ liệu** (`data/taste/`): mỗi dòng của `review_items.csv` là một món được nhắc trong một review, kèm trọng số khen chê; `item_vectors.csv` là tag của 37 món (loại, nhân, vị, hình thức, mức giá); `customers.csv` là kênh mua của khách.
- **Đặc trưng:** chỉ dùng món nhắc trong review không chê. Món gom thành 9 nhóm (gà truyền thống, gà cay, burger, cơm, mì Ý, ăn kèm, tráng miệng, nước, combo). Cột số = tỷ lệ % từng nhóm + số món; cột phân loại = nhóm món đi kèm chính và kênh mua.
- **K = 6** trên 206 khách có từ 2 lượt nhắc món: Hội Hảo Ngọt (64, gà + tráng miệng), Hội Khoai Giòn (51, gà + món ăn kèm), Hội Mê Cay (35, gà cay), Hội Mì Ý (20), Hội Ăn Thả Ga (19, gọi nhiều món mỗi lần), Hội Burger (17).
- **Tag yêu thích của cụm:** tag có điểm trung bình trong cụm ≥ 1,3 lần mức chung (bỏ tag hình thức và giá), vd Hội Mê Cay: vị cay, gà; Hội Hảo Ngọt: tráng miệng, sốt ngọt.

**Xếp nhóm khách trên web:** từ 2 phần món đã đặt thì tính theo đơn hàng; chưa đủ thì theo các nhóm món khách tự chọn trong trang Tài khoản (không bắt buộc, bỏ trống thì chưa có gợi ý riêng).

## Chức năng chính

- **Khách hàng:** đăng ký/đăng nhập (giữ đăng nhập 7 ngày bằng cookie), xem món, giỏ hàng, đặt hàng (COD hoặc chuyển khoản), đánh giá 1–5 sao, hủy đơn chờ xác nhận, combo và ưu đãi gợi ý theo nhóm.
- **Combo theo tuần:** mỗi cụm 2 combo (1 người, 2 người) random từ món hợp khẩu vị cụm, có ít nhất 2 tag yêu thích. Giá bằng giá lẻ giảm 10%, làm tròn xuống đuôi 5.000₫ hoặc 9.000₫. Admin duyệt hoặc random lại; chưa từng duyệt thì dùng 12 combo mặc định.
- **Ưu đãi theo trạng thái khách:** dựa trên việc khách còn đặt trong 30 ngày hay không và sao trung bình, gồm voucher 20k, 30k hoặc 50k.
- **Quản trị:** quản lý đơn hàng, duyệt combo tuần, tạo thử khách mới, tổng quan các cụm, danh sách khách hàng và tài khoản (tải CSV).

## Dữ liệu mẫu (Quản trị → Tạo thử khách mới)

| Khách hay gọi | Cụm |
|---|---|
| Gà rán truyền thống, Tráng miệng | Hội Hảo Ngọt |
| Gà rán truyền thống, Khoai, gà viên, salad (ăn kèm) | Hội Khoai Giòn |
| Gà cay | Hội Mê Cay |
| Gà rán truyền thống, Mì Ý | Hội Mì Ý |
| Burger | Hội Burger |
| Gà rán truyền thống, Cơm | Hội Ăn Thả Ga |

## Phân tích (không bắt buộc)

```bash
pip install jupyter matplotlib gower
venv\Scripts\python analysis\compare_clustering.py
```

`compare_clustering.py` (dataset Gen Z) so sánh K-Prototypes với K-Means, K-Modes và Hierarchical (K = 2…8). Kết quả ghi vào `analysis/outputs/`, biểu đồ vào `analysis/figures/so_sanh/`.
