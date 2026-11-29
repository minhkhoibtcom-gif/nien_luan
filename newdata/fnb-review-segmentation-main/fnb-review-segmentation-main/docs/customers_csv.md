# Mô tả file `customers.csv`

**Đường dẫn:** `data/features/kfc/customers.csv` (bản gốc là `customers.parquet`, cùng thư mục)
**Sinh ra bởi:** `uv run fnbseg build --chain kfc` (bước 4, [src/fnbseg/customers.py](../src/fnbseg/customers.py))
**Một dòng là:** một khách hàng (một người viết review Google Maps), đã ẩn danh
**Kích thước (29/11/2026):** 1.343 dòng × 37 cột
**Dùng để:** làm đầu vào cho bước 5 (phân cụm). Bản đã chuẩn hóa nằm ở `customers_scaled.csv`.

Chỉ khách có **ít nhất 1 món được nhắc** trong review mới có mặt trong file. Trong 5.601 khách có review sạch, 1.343 khách thỏa điều kiện này.

## Các nhóm cột

| Nhóm | Số cột | Tiền tố / tên | Ý nghĩa |
|---|---|---|---|
| Khóa | 1 | `reviewer_hash` | Mã khách đã băm |
| Khẩu vị | 23 | `taste__<nhóm>:<tag>` | Khách thích hay chê từng đặc điểm món |
| Hành vi | 12 | `n_reviews`, `avg_stars`, … | Thói quen và mức chi tiêu |
| Nhãn | 1 | `is_train` | Có dùng để huấn luyện phân cụm hay không |

---

## 1. Khóa

| Cột | Kiểu | Mô tả |
|---|---|---|
| `reviewer_hash` | chuỗi 20 ký tự hex | HMAC-SHA256 của Google reviewer ID với khóa bí mật `REVIEWER_HASH_SALT`. Cùng một người luôn ra cùng một mã nếu giữ nguyên salt. Không thể suy ngược ra tài khoản Google. Duy nhất trong file. Nối được với cột cùng tên trong `review_items.csv` và `reviews_clean.parquet`. |

## 2. Khẩu vị (`taste__*`, 23 cột)

**Cách tính.** Với mỗi khách, lấy tất cả món khách nhắc (từ `review_items.csv`):

> taste = Σ (trọng số × vector món) / Σ |trọng số|

- **Trọng số** của một món lấy theo số sao của review: 5 sao → +2, 4 sao → +1, 3 sao → 0, 1–2 sao → −1. Món nằm trong trường "Những món ăn đề xuất" được ít nhất +1. Món đứng sau chữ "hết" / "không có" có trọng số 0. Nếu khách nhắc cùng một món ở nhiều review thì trọng số được cộng dồn.
- **Vector món** lấy từ `item_vectors.csv`: 1 nếu món có tag, 0 nếu không.

**Cách đọc.** Vì vector món là 0/1, mỗi cột là **tỷ lệ khen ròng** cho tính chất đó:

> taste__X = (tổng trọng số các món có tag X) / (tổng |trọng số| mọi món khách nhắc)

- `1.0`: mọi món khách nhắc đều có tính chất X và đều được khen.
- `0.5`: một nửa "lượng khen" của khách rơi vào món có X.
- `0`: khách không nhắc món nào có X, hoặc khen chê cân bằng.
- `-1.0`: mọi món khách nhắc đều có X và đều bị chê.
- Giá trị luôn nằm trong khoảng −1 đến 1.
- Nếu tất cả trọng số của khách bằng 0 (ví dụ chỉ nhắc món 3 sao) thì cả 23 cột bằng 0.

Ví dụ: khách khen gà rán (+3 sau khi cộng dồn) và chê burger tôm (−1) → `taste__loai:ga` = 3/4 = 0.75, `taste__dam:tom` = −1/4 = −0.25, `taste__hinh_thuc:mon_le` = (3 − 1)/4 = 0.5.

| Cột | Tag nghĩa là | Số khách khác 0 |
|---|---|---|
| `taste__loai:ga` | Món gà (gà rán, gà quay, tenders) | 1.080 |
| `taste__loai:burger` | Burger | 55 |
| `taste__loai:com` | Cơm | 35 |
| `taste__loai:mi_y` | Mì Ý | 51 |
| `taste__loai:an_kem` | Ăn kèm / ăn nhẹ (khoai, salad, gà viên, súp…) | 167 |
| `taste__loai:nuoc` | Nước uống | 39 |
| `taste__loai:trang_mieng` | Tráng miệng (bánh trứng, kem) | 168 |
| `taste__dam:ga` | Đạm từ gà | 1.145 |
| `taste__dam:bo` | Đạm từ bò | 0 |
| `taste__dam:tom` | Đạm từ tôm | 16 |
| `taste__dam:ca` | Đạm từ cá | 0 |
| `taste__dam:khong` | Món không có đạm (khoai, nước, tráng miệng…) | 313 |
| `taste__vi:cay` | Vị cay (zinger, gà rán cay, mắm tỏi) | 105 |
| `taste__vi:pho_mai` | Vị phô mai | 8 |
| `taste__vi:sot_ngot` | Sốt ngọt (mì Ý, nanban, bánh trứng…) | 277 |
| `taste__vi:bo_toi` | Vị bơ tỏi | 0 |
| `taste__vi:truyen_thong` | Vị truyền thống, không sốt | 1.143 |
| `taste__hinh_thuc:mon_le` | Món lẻ | 1.303 |
| `taste__hinh_thuc:combo_1` | Combo 1 người | 4 |
| `taste__hinh_thuc:combo_nhom` | Combo nhóm / xô gà | 7 |
| `taste__gia:re` | Món dưới 40.000 ₫ | 1.236 |
| `taste__gia:trung_binh` | Món từ 40.000 đến dưới 100.000 ₫ | 139 |
| `taste__gia:cao` | Món từ 100.000 ₫ | 7 |

Nhóm `loai`, `dam`, `vi` được gán tay trong [config/menus/kfc.csv](../config/menus/kfc.csv). Nhóm `hinh_thuc` suy từ cột `group`, nhóm `gia` suy từ giá. Bộ tag cố định trong [config/features.yaml](../config/features.yaml).

`dam:bo`, `dam:ca` và `vi:bo_toi` luôn bằng 0: menu KFC không có món bò hoặc cá, và chưa khách nào nhắc món bơ tỏi. Các cột này vẫn được giữ để không gian tag không đổi khi thêm chuỗi hoặc món khác.

## 3. Hành vi (12 cột)

Tính trên **mọi review sạch** của khách (`reviews_clean.parquet`), kể cả review không nhắc món. Riêng `n_items` và `combo_ratio` tính trên các món đã tách được.

| Cột | Kiểu / đơn vị | Mô tả | Thiếu (NaN) | Trung vị |
|---|---|---|---|---|
| `n_reviews` | số nguyên | Số review sạch của khách. Google chỉ cho mỗi người một review ở mỗi địa điểm, nên `n_reviews ≥ 2` nghĩa là khách đã review ít nhất 2 chi nhánh. Phân bố: 1 → 1.212 khách, 2 → 107, 3 → 18, 4 → 5, 6 → 1. | 0 | 1 |
| `n_items` | số nguyên | Số món khác nhau khách đã nhắc | 0 | 1 |
| `avg_stars` | 1–5 | Số sao trung bình | 0 | 5 |
| `avg_price_vnd` | ₫ | Trung bình của "Giá mỗi người" khách chọn. Mỗi review lấy điểm giữa khoảng giá: "100–200 N ₫" → 150.000; "1–100.000 ₫" → 50.000,5. | 789 | 150.000 |
| `combo_ratio` | 0–1 | Tỷ lệ món là combo trong các món khách nhắc | 0 | 0 |
| `avg_rating_food` | 1–5 | Điểm "Đồ ăn" trung bình | 252 | 5 |
| `avg_rating_service` | 1–5 | Điểm "Dịch vụ" trung bình | 243 | 5 |
| `avg_rating_atmosphere` | 1–5 | Điểm "Bầu không khí" trung bình | 288 | 5 |
| `share_dine_in` | 0–1 | Tỷ lệ review chọn "Ăn tại chỗ", tính trên các review có điền hình thức | 633 | 1 |
| `share_takeout` | 0–1 | Tỷ lệ review chọn "Mua mang đi" | 633 | 0 |
| `share_delivery` | 0–1 | Tỷ lệ review chọn "Giao tận nơi" | 633 | 0 |
| `avg_group_size` | người | Số người lấy từ "Quy mô nhóm" ("2 người, Phù hợp với mọi quy mô nhóm" → 2) | 1.316 | 2 |

**Giá trị thiếu** nghĩa là khách không điền mục đó trên Google. Trong `customers.csv` các ô này để trống. Trong `customers_scaled.csv` chúng được điền bằng trung vị của tập huấn luyện trước khi chuẩn hóa. `avg_group_size` thiếu tới 98%, nên gần như không có tác dụng.

## 4. Nhãn

| Cột | Kiểu | Mô tả |
|---|---|---|
| `is_train` | True / False | True khi `n_items ≥ 2` (ngưỡng `customers.min_items_for_training` trong `features.yaml`). Chỉ khách True được dùng để fit scaler và huấn luyện phân cụm; khách False sẽ được gán cụm sau. Hiện có 272 True, 1.071 False. |

---

## Ví dụ một dòng

Khách `002181e780d362c96111` viết 1 review 5 sao, nhắc "combo 2 người" và "gà giòn":

| Cột | Giá trị | Vì sao |
|---|---|---|
| `n_reviews`, `n_items` | 1, 2 | 1 review, 2 món: `combo_nhom_2` và `ga_ran` |
| `combo_ratio` | 0.5 | 1 trong 2 món là combo |
| `taste__loai:ga`, `taste__dam:ga`, `taste__vi:truyen_thong` | 1.0 | cả hai món đều có tính chất này, và đều được khen: (2 + 2) / 4 |
| `taste__hinh_thuc:combo_nhom`, `taste__gia:cao`, `taste__loai:nuoc`, `taste__loai:an_kem` | 0.5 | chỉ combo nhóm có (169.000 ₫, kèm nước và khoai): 2 / 4 |
| `taste__hinh_thuc:mon_le`, `taste__gia:re` | 0.5 | chỉ gà rán có (món lẻ, 37.000 ₫): 2 / 4 |
| 14 cột `taste__*` còn lại | 0 | không món nào của khách có tính chất đó |
| `avg_price_vnd` | 150.000 | khách chọn giá "100–200 N ₫" |
| `share_dine_in` | 1.0 | khách chọn "Ăn tại chỗ" |
| `avg_rating_*`, `avg_group_size` | trống | khách không chấm điểm khía cạnh, không điền quy mô nhóm |
| `is_train` | True | có 2 món |

## Lưu ý khi dùng

- Khẩu vị là **suy ra từ review**, không phải lịch sử mua hàng. Khách chỉ nhắc món mình muốn nhắc.
- `taste__loai:ga` và `taste__dam:ga` gần như luôn đi cùng nhau vì hầu hết món KFC là gà. Nên xem xét bỏ bớt một cột hoặc giảm trọng số khi phân cụm.
- 5 sao chiếm phần lớn review, một phần do chi nhánh tặng quà cho khách viết review. Vì vậy cột khẩu vị nghiêng về phía dương.
- Dữ liệu đến từ 15 chi nhánh ở khu Thủ Đức cũ và 3 chi nhánh ở trung tâm, chưa đại diện cho toàn TP.HCM.
- File được ghi lại mỗi lần chạy `fnbseg build` (cả `.parquet` và `.csv`). Các con số trong tài liệu này là của lần build ngày 29/11/2026.
