# Mô tả 4 file CSV đầu ra của bước 2–4

Cả 4 file nằm trong `data/features/kfc/`, được ghi lại mỗi lần chạy `uv run fnbseg build --chain kfc` ([src/fnbseg/build.py](../src/fnbseg/build.py)). Mỗi file có một bản `.parquet` cùng tên, dùng cho code; bản `.csv` mã hóa UTF-8 có BOM, mở được bằng Excel. Các con số trong tài liệu này là của lần build ngày 29/11/2026.

| File | Bước | Một dòng là | Kích thước | Dùng để |
|---|---|---|---|---|
| [item_vectors.csv](#1-item_vectorscsv) | 2 | một món trong menu | 49 × 24 | Biểu diễn món bằng tag, chấm điểm gợi ý |
| [review_items.csv](#2-review_itemscsv) | 3 | một món được nhắc trong một review | 1.775 × 14 | Biết khách nhắc món gì, khen hay chê |
| [customers.csv](#3-customerscsv) | 4 | một khách | 1.343 × 37 | Khẩu vị và hành vi của khách, chưa chuẩn hóa |
| [customers_scaled.csv](#4-customers_scaledcsv) | 4 | một khách | 1.343 × 37 | Đầu vào cho phân cụm (bước 5) |

## Các file liên kết với nhau thế nào

```mermaid
erDiagram
    item_vectors ||--o{ review_items : "item_id"
    review_items }o--|| customers : "reviewer_hash"
    customers ||--|| customers_scaled : "reviewer_hash"

    item_vectors {
        string item_id PK
        float tag_columns "23 cột tag"
    }
    review_items {
        string review_id
        string reviewer_hash FK
        string item_id FK
        int weight
    }
    customers {
        string reviewer_hash PK
        float taste_columns "23 cột taste__"
        float behavior_columns "12 cột hành vi"
        bool is_train
    }
    customers_scaled {
        string reviewer_hash PK
        float same_columns "đã chuẩn hóa"
        bool is_train
    }
```

Luồng tính toán: `review_items.weight` × vector món trong `item_vectors` → cột `taste__*` của `customers` → chuẩn hóa → `customers_scaled`.

Nối thêm dữ liệu gốc: `review_id`, `reviewer_hash` và `place_id` nối được với `data/processed/reviews_clean.parquet` (nội dung review), còn `place_id` nối được với `data/branches/kfc.csv` (tên và địa chỉ chi nhánh). `item_id` nối được với [config/menus/kfc.csv](../config/menus/kfc.csv) (tên món, giá).

---

## 1. `item_vectors.csv`

**Một dòng = một món** trong menu KFC (49 món, gồm cả 2 món đã bỏ khỏi menu là `ga_ran_cay` và `kem`). Sinh ra từ [config/menus/kfc.csv](../config/menus/kfc.csv) và bộ tag trong [config/features.yaml](../config/features.yaml), code ở [src/fnbseg/menu.py](../src/fnbseg/menu.py).

| Cột | Kiểu | Mô tả |
|---|---|---|
| `item_id` | chuỗi | Mã món, ví dụ `ga_ran`, `burger_zinger`. Khóa chính. |
| 23 cột `<nhóm>:<tag>` | 0 hoặc 1 | **1 = món có tính chất đó, 0 = không.** |

**Tag lấy từ đâu:**
- `loai`, `dam`, `vi`: gán tay trong menu (bản nháp, cần người hiểu menu duyệt lại).
- `hinh_thuc`: suy từ cột `group` của menu (món lẻ / combo 1 người / combo nhóm).
- `gia`: suy từ giá thật trên website (dưới 40.000 ₫ là rẻ, dưới 100.000 ₫ là trung bình, còn lại là cao).

Mỗi món có 5–9 tag; combo có nhiều tag hơn vì gồm nhiều loại món. Số món có từng tag: `hinh_thuc:mon_le` 36, `dam:ga` 33, `gia:trung_binh` 26, `vi:truyen_thong` 24, `loai:an_kem` 21, … `dam:bo`, `dam:ca` 0.

**Ví dụ:**

| Tag | `ga_ran` | `burger_zinger` | `combo_nhom_2` |
|---|---|---|---|
| `loai:ga` | 1 | | 1 |
| `loai:burger` | | 1 | |
| `loai:an_kem` | | | 1 |
| `loai:nuoc` | | | 1 |
| `dam:ga` | 1 | 1 | 1 |
| `vi:cay` | | 1 | |
| `vi:truyen_thong` | 1 | | 1 |
| `hinh_thuc:mon_le` | 1 | 1 | |
| `hinh_thuc:combo_nhom` | | | 1 |
| `gia:re` | 1 | | |
| `gia:trung_binh` | | 1 | |
| `gia:cao` | | | 1 |

(ô trống = 0)

Món mới chỉ cần chọn tag là có vector ngay, không cần huấn luyện lại (`TagSpace.vectorize_tags` trong `data/models/kfc_features.joblib`).

**Tùy chọn khác.** Đặt `item_vector: idf_l2` trong `config/features.yaml` để dùng kiểu cũ: nhân IDF = ln((1 + 49) / (1 + số món có tag)) + 1 (tag càng phổ biến càng nhẹ) rồi chuẩn hóa độ dài về 1. Dù chọn kiểu nào, IDF vẫn được tính và lưu trong `kfc_features.joblib` (`tag_space.idf`) để bước chấm điểm gợi ý có thể dùng làm trọng số, tránh việc tag phổ biến như `dam:ga` chi phối độ giống.

## 2. `review_items.csv`

**Một dòng = một món được nhắc trong một review.** Một review nhắc 2 món sẽ có 2 dòng. Review không nhắc món nào thì không có dòng nào. Code ở [src/fnbseg/extract.py](../src/fnbseg/extract.py).

Tổng quan: 1.775 dòng, đến từ 1.395 review của 1.343 khách ở 17 chi nhánh, nhắc tới 38 món khác nhau.

| Cột | Kiểu | Mô tả |
|---|---|---|
| `review_id` | chuỗi | Mã review của Google. Nối với `reviews_clean.parquet`. |
| `reviewer_hash` | chuỗi 20 hex | Mã khách đã băm. Nối với `customers.csv`. |
| `chain` | chuỗi | Chuỗi, hiện chỉ có `kfc`. |
| `place_id` | chuỗi | Mã chi nhánh trên Google Maps. Nối với `data/branches/kfc.csv`. |
| `published_at` | ngày giờ UTC | Thời điểm đăng review. |
| `stars` | 1–5 | Số sao của review. |
| `item_id` | chuỗi | Món được nhắc. Nối với `item_vectors.csv` và menu. |
| `source` | `text` / `recommended` / `both` | Món tìm thấy ở đâu: trong nội dung review (1.494 dòng), trong trường "Những món ăn đề xuất" của Google (264), hoặc cả hai (17). |
| `alias` | chuỗi | Tên gọi trong menu đã khớp, ví dụ "Gà Rán", "gà giòn". Với `recommended` là tên món khách chọn trên Google. |
| `matched_text` | chuỗi | Đoạn chữ thực tế trong review đã khớp, ví dụ "gà rán". Dùng để kiểm tra tay. |
| `score` | 85–100 | Độ giống giữa alias và đoạn chữ. 100 = khớp chính xác. Trung vị 100. |
| `method` | `exact` / `fuzzy` / `recommended` | Cách khớp: chính xác theo từ (1.505), gần đúng cho lỗi chính tả (6), hoặc từ trường món đề xuất (264). |
| `out_of_stock` | True / False | Món đứng ngay sau "hết", "không có", "không còn" (9 dòng). Khách đang chê việc hết món chứ không chê món. |
| `weight` | −1 / 0 / 1 / 2 | Trọng số khen chê, xem bên dưới. |

**Cách tính `weight`:**

| Trường hợp | weight |
|---|---|
| Review 5 sao | +2 |
| Review 4 sao | +1 |
| Review 3 sao, hoặc `out_of_stock = True` | 0 |
| Review 1–2 sao | −1 |
| Món có trong "Những món ăn đề xuất" (`source` là `recommended` hoặc `both`) | lấy giá trị lớn hơn giữa trọng số theo sao và +1 |

Phân bố thực tế: +2 → 1.187 dòng, +1 → 134, 0 → 53, −1 → 401.

**Ví dụ một dòng:** review 4 sao năm 2020, khách viết "gà rán" → `item_id = ga_ran`, `source = text`, `method = exact`, `score = 100`, `weight = +1`.

**Lưu ý:**
- Trọng số áp cho cả review, chưa phân biệt khen chê từng món. Một review 1 sao chê nhân viên nhưng có nhắc "gà" thì gà vẫn bị −1.
- Kiểm tra độ chính xác bằng file `data/eval/kfc_extraction_sample.csv` và lệnh `uv run fnbseg extract-eval --chain kfc`.

## 3. `customers.csv`

**Một dòng = một khách** có ít nhất 1 món được nhắc. Có 1.343 khách, 37 cột:

| Nhóm | Cột |
|---|---|
| Khóa | `reviewer_hash` |
| Khẩu vị (23) | `taste__<nhóm>:<tag>` = Σ(weight × vector món) / Σ\|weight\|, gộp theo từng khách. Vì vector món là 0/1, mỗi cột là **tỷ lệ khen ròng** cho tính chất đó, trong khoảng −1 đến 1 |
| Hành vi (12) | `n_reviews`, `n_items`, `avg_stars`, `avg_price_vnd`, `combo_ratio`, `avg_rating_food`, `avg_rating_service`, `avg_rating_atmosphere`, `share_dine_in`, `share_takeout`, `share_delivery`, `avg_group_size` |
| Nhãn | `is_train` = có ít nhất 2 món (272 khách) |

Giá trị thiếu để trống. Mô tả đầy đủ từng cột, số liệu và ví dụ: **[docs/customers_csv.md](customers_csv.md)**.

## 4. `customers_scaled.csv`

**Cùng khách, cùng thứ tự cột với `customers.csv`**, nhưng 35 cột số đã được xử lý để đưa vào phân cụm. `reviewer_hash` và `is_train` giữ nguyên.

**Cách tính:**
1. Ô thiếu được điền bằng trung vị của cột đó, tính trên 272 khách `is_train = True`. Ví dụ `avg_price_vnd` thiếu được điền 150.000. Cột nào toàn thiếu trong tập train thì điền 0.
2. StandardScaler fit trên tập train: mỗi cột = (giá trị − trung bình train) / độ lệch chuẩn train.
3. Áp dụng cùng phép biến đổi cho cả 1.071 khách `is_train = False`.

**Cách đọc:** 0 = bằng mức trung bình của khách train; +1 = cao hơn trung bình 1 độ lệch chuẩn. Trên tập train, mỗi cột có trung bình 0 và độ lệch chuẩn 1. File không còn ô trống.

Bộ tham số (trung vị, trung bình, độ lệch chuẩn) được lưu trong `data/models/kfc_features.joblib` (`scaler`). Khi web tạo vector cho khách mới phải dùng đúng bộ này.

**Lưu ý trước khi phân cụm:**
- Cột hiếm bị phóng đại: `taste__hinh_thuc:combo_1` chỉ có 4 khách khác 0 nên độ lệch chuẩn rất nhỏ, kéo giá trị tới −38.0. Tương tự `combo_nhom` −18.1, `gia:cao` −18.1, `vi:pho_mai` 16.5, `dam:tom` 13.0. Với K-Means, vài cột này có thể lấn át phần còn lại. Nên cân nhắc bỏ cột hiếm, cắt ngưỡng (ví dụ ±5) hoặc giảm trọng số trước khi phân cụm.
- 3 cột `taste__dam:bo`, `taste__dam:ca`, `taste__vi:bo_toi` có độ lệch chuẩn 0 nên luôn bằng 0, không ảnh hưởng tới khoảng cách.
- Cột hành vi bị điền nhiều (ví dụ `avg_group_size` thiếu 98%) gần như không mang thông tin; các khách bị điền đều nhận cùng một giá trị.
