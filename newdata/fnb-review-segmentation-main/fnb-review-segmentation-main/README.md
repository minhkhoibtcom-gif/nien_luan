# fnb-review-segmentation

Phân khúc khách hàng và gợi ý món cho chuỗi đồ ăn nhanh tại TP.HCM, dựa trên review Google Maps (ý tưởng gốc: [concept.md](concept.md)).

Đã làm: bước 1–4 (thu thập → gắn tag món → tách món từ review → vector khách). Chưa làm: bước 5–7 (phân cụm, chấm điểm gợi ý, đánh giá) và API.

## Chạy nhanh

```powershell
uv sync --group dev
Copy-Item .env.example .env                                            # điền APIFY_TOKEN, REVIEWER_HASH_SALT
uv run fnbseg collect --chain kfc --max-branches 3 --max-reviews 50   # bước 1
uv run fnbseg build --chain kfc                                      # bước 2–4
uv run fnbseg status
```

---

## Đường đi của dữ liệu

### Toàn cảnh

```mermaid
flowchart TD
    GM[("Google Maps")]

    subgraph S1["Bước 1 · Thu thập và làm sạch · fnbseg collect"]
        A1["discover<br/>Apify: crawler-google-places<br/>tìm chi nhánh theo tên chuỗi"]
        B1[/"data/branches/kfc.csv<br/>danh sách chi nhánh"/]
        A2["reviews<br/>Apify: Google-Maps-Reviews-Scraper<br/>bỏ PII phía server, băm reviewerId"]
        B2[/"data/reviews/sanitized/kfc/*.parquet<br/>review đã ẩn danh, mỗi lần cào 1 file"/]
        B3[/"data/reviews/manifest.jsonl<br/>chi nhánh nào đã cào"/]
        A3["clean<br/>gộp, bỏ trùng, chuẩn hóa chữ,<br/>loại review rỗng hoặc quá ngắn"]
        B4[/"data/processed/reviews_clean.parquet"/]
    end

    subgraph CFG["Cấu hình nhập tay"]
        M[/"config/menus/kfc.csv<br/>món, giá, tag, tên gọi khác"/]
        T[/"config/features.yaml<br/>bộ tag cố định, trọng số sao"/]
    end

    subgraph S24["Bước 2–4 · fnbseg build"]
        A4["Bước 2 · vector món<br/>0/1 theo tag"]
        B5[/"item_vectors.parquet"/]
        A5["Bước 3 · tách món<br/>rapidfuzz + trọng số sao"]
        B6[/"review_items.parquet"/]
        B7[/"data/eval/kfc_extraction_sample.csv<br/>mẫu để kiểm tra tay"/]
        A6["Bước 4 · vector khách<br/>khẩu vị + hành vi → StandardScaler"]
        B8[/"customers.parquet<br/>customers_scaled.parquet"/]
        B9[/"data/models/kfc_features.joblib<br/>TagSpace + scaler + config"/]
    end

    NEXT["Bước 5 · phân cụm K-Means<br/>(chưa làm)"]

    GM --> A1 --> B1 --> A2
    GM --> A2
    A2 --> B2 & B3
    B3 -. "lần sau bỏ qua chi nhánh đã cào" .-> A2
    B2 --> A3 --> B4
    M & T --> A4 --> B5
    B4 --> A5
    M --> A5
    A5 --> B6 & B7
    B5 & B6 & B4 --> A6
    A6 --> B8 & B9
    B8 --> NEXT
```

### Số lượng sau mỗi bước (KFC, 29/11/2026)

| Điểm trên đường đi | Số lượng | Ghi chú |
|---|---|---|
| Chi nhánh KFC ở TP.HCM | 84 | `discover`, chi phí $0.43 |
| Chi nhánh đã cào review | 18 | cụm 15 chi nhánh ở Thủ Đức cũ (bán kính 7.8 km, toàn bộ review, `--cluster`) + 3 chi nhánh chạy thử ở trung tâm (50 review mỗi nơi) |
| Review nhận về | 12.993 | chi phí ~$7.8, dùng 2 token |
| Review sau `clean` | 5.884 | 5.773 review không có chữ, 1.336 review dưới 3 từ |
| Khách (reviewer) | 5.601 | 231 khách review từ 2 chi nhánh trở lên |
| Review tách được ít nhất 1 món | 1.395 | 24% |
| Khách có vector khẩu vị | 1.343 | |
| Khách đủ điều kiện huấn luyện (≥ 2 món) | 272 | 35 trong số này có món từ ≥ 2 review |

### Một review đi qua pipeline như thế nào

Ví dụ minh họa (dữ liệu giả):

| Bước | Dữ liệu tại bước đó |
|---|---|
| Apify trả về | `reviewerId: "1107…"`, `name: "Nguyễn Văn A"`, `stars: 5`, `text: "Cơm gà rán ngonnn 😋, khoai hơi nguội"`, `reviewContext: {"Loại đơn đặt món": "Ăn tại chỗ", "Giá mỗi người": "100-200 N ₫"}` |
| `reviews` → sanitized | `name` bị bỏ ngay phía Apify; `reviewer_hash: "9f3a…"` (HMAC); `service_type: "Ăn tại chỗ"`; `price_min_vnd: 100000`, `price_max_vnd: 200000` |
| `clean` → reviews_clean | `text_norm: "cơm gà rán ngonn , khoai hơi nguội"` (viết thường, bỏ emoji, gộp chữ lặp) |
| Bước 3 → review_items | 2 dòng: `com_ga_ran` (khớp "cơm gà rán", thắng alias ngắn hơn là "gà rán" và "gà") và `khoai_tay_chien` (khớp "khoai"); 5 sao nên cả hai có `weight = +2` |
| Bước 4 → customers | vector khách = (2·v(com_ga_ran) + 2·v(khoai_tay_chien)) / 4; `n_items = 2` nên `is_train = True`; `avg_price_vnd = 150000`, `share_dine_in = 1.0` |

### Quyền riêng tư: mỗi trường của review đi đâu

```mermaid
flowchart LR
    R["Review từ Apify"]
    R -->|"name, reviewerUrl,<br/>reviewerPhotoUrl, reviewUrl"| X["Bỏ ngay phía Apify (omit)<br/>không bao giờ tải về máy"]
    R -->|"reviewerId"| H["HMAC-SHA256 với REVIEWER_HASH_SALT<br/>→ reviewer_hash"]
    R -->|"reviewImageUrls"| C["chỉ giữ số lượng → n_images"]
    R -->|"responseFromOwnerText"| O["chỉ giữ có/không → has_owner_response"]
    R -->|"stars, text, ngày,<br/>reviewContext, điểm khía cạnh"| K["Giữ lại, chuẩn hóa tên cột"]
    R -.->|"sau khi tải xong"| D["Xóa dataset trên Apify"]
```

Văn bản review vẫn có thể chứa tên riêng do người viết tự nhắc; phần này chưa được lọc.

---

## Chi tiết từng bước

### Bước 1 · Thu thập và làm sạch ([src/fnbseg/scrape/](src/fnbseg/scrape/))

| Lệnh | Việc làm | Code |
|---|---|---|
| `discover` | Tìm "KFC" quanh "Ho Chi Minh City", giữ chi nhánh có tên bắt đầu bằng tên chuỗi và địa chỉ ở HCM | [branches.py](src/fnbseg/scrape/branches.py) |
| `reviews` | Cào review theo lô 10 chi nhánh, `language=vi`, ẩn danh ngay khi nhận | [reviews.py](src/fnbseg/scrape/reviews.py), [sanitize.py](src/fnbseg/scrape/sanitize.py) |
| `clean` | Bỏ trùng theo `review_id` (lần cào sau thắng), chọn `text_vi` (bản dịch nếu review không phải tiếng Việt), chuẩn hóa thành `text_norm`, loại review dưới 3 từ | [clean.py](src/fnbseg/scrape/clean.py), [textnorm.py](src/fnbseg/textnorm.py) |
| `collect` | Chạy `discover` (nếu chưa có danh sách chi nhánh) → `reviews` → `clean` | [cli.py](src/fnbseg/cli.py) |

- `--dry-run` in input gửi Apify và chi phí ước lượng, không gọi API.
- `--cluster`: tự chọn cụm chi nhánh gần nhau vừa ngân sách và lấy **toàn bộ** review mỗi chi nhánh, để có nhiều khách review ở nhiều chi nhánh. Nếu chỉ cào một phần f số review mỗi chi nhánh, xác suất bắt được cả hai review của cùng một khách chỉ khoảng f², nên cào sâu một cụm tốt hơn cào nông nhiều nơi. `--center lat,lng` để tự chọn tâm, `--budget-usd` để giới hạn ngân sách.
- Nhiều token: khai báo `APIFY_TOKEN`, `APIFY_TOKEN2`, ... trong `.env`. Mỗi lô dùng token đầu tiên còn đủ credit cho trần chi phí của lô; hết credit ở mọi token thì dừng êm, các lô đã xong vẫn được lưu.
- `--rescrape` để cào lại chi nhánh đã cào, `--since YYYY-MM-DD` để chỉ lấy review mới.
- Lệnh dừng nếu chi phí ước lượng vượt `max_cost_usd` trong [config/scrape.yaml](config/scrape.yaml).
- Khóa tiếng Việt của Google được map sang cột chuẩn: `Loại đơn đặt món` → `service_type`, `Loại hình bữa ăn` → `meal_type`, `Quy mô nhóm` → `group_size`, `Những món ăn đề xuất` → `recommended_dishes`. Khóa lạ được giữ trong `context_extra`.

### Bước 2 · Vector món ([menu.py](src/fnbseg/menu.py))

- Menu KFC lấy từ kfcvietnam.com.vn/menu (29/11/2026), 49 món. Các biến thể size và số miếng được gộp thành món gốc. Món có `available=0` là món review còn nhắc nhưng đã bỏ khỏi menu.
- Bộ tag cố định (23 tag) trong [config/features.yaml](config/features.yaml). `loai`, `dam`, `vi` nhập tay trong menu; `hinh_thuc` suy từ cột `group`; `gia` suy từ giá (dưới 40k là rẻ, dưới 100k là trung bình).
- Vector món 0/1: 1 = món có tính chất đó (`item_vector: binary` trong `features.yaml`). Tùy chọn `idf_l2` nhân IDF rồi chuẩn hóa độ dài. IDF luôn được lưu sẵn để bước chấm điểm dùng làm trọng số.
- Món mới: `TagSpace.vectorize_tags(tags)` cho vector ngay, không cần huấn luyện lại.

### Bước 3 · Tách món ([extract.py](src/fnbseg/extract.py))

```mermaid
flowchart TD
    IN["Một review đã clean"] --> Q{"text_norm có dấu?"}
    Q -->|"có"| A["So khớp có dấu<br/>(kèm ≠ kem, trả ≠ trà)"]
    Q -->|"không"| B["So khớp bỏ dấu,<br/>bỏ alias một từ ≤ 4 ký tự"]
    A & B --> E["Mỗi alias: khớp chính xác theo từ;<br/>nếu không có và alias ≥ 6 ký tự → fuzzy ≥ 90, trọn từ, số phải trùng"]
    E --> OV["Alias chồng lấn: alias dài thắng<br/>cơm gà rán > gà rán > gà"]
    OV --> OOS{"Đứng sau 'hết' / 'không có'?"}
    OOS -->|"có"| W0["weight = 0, out_of_stock"]
    OOS -->|"không"| WS["weight theo sao<br/>5→+2 · 4→+1 · 3→0 · 1–2→−1"]
    IN --> REC["recommended_dishes<br/>so khớp WRatio ≥ 85"]
    REC --> WR["weight = max(theo sao, +1)"]
    W0 & WS & WR --> OUT[/"review_items.parquet<br/>một dòng mỗi (review, món)"/]
```

Đo độ chính xác: điền cột `true_items` trong `data/eval/kfc_extraction_sample.csv` (các item_id cách nhau bởi `|`, hoặc `none` nếu review không nhắc món nào), rồi chạy `uv run fnbseg extract-eval --chain kfc` để xem precision, recall và F1.

### Bước 4 · Vector khách ([customers.py](src/fnbseg/customers.py))

- Vector khẩu vị = Σ(trọng số × vector món) / Σ|trọng số|, cộng dồn theo từng (khách, món) trước. Với vector món 0/1, mỗi cột là tỷ lệ khen ròng cho một tính chất, trong khoảng −1 đến 1.
- 12 feature hành vi: số review, số món, sao trung bình, giá trung bình, tỷ lệ combo, điểm đồ ăn/dịch vụ/không khí, tỷ lệ ăn tại chỗ/mang đi/giao hàng, quy mô nhóm.
- `is_train` = khách có ít nhất 2 món. Giá trị thiếu được điền bằng trung vị tập train, rồi StandardScaler fit trên tập train.
- Hàm `customer_features` và file `kfc_features.joblib` là pipeline dùng chung cho huấn luyện và web.

## Cấu trúc file dữ liệu

Mô tả chi tiết 4 file CSV đầu ra của bước 2–4 (`item_vectors`, `review_items`, `customers`, `customers_scaled`): **[docs/features_csv.md](docs/features_csv.md)**.

| File | Một dòng là | Cột chính |
|---|---|---|
| `data/branches/kfc.csv` | một chi nhánh | `place_id`, `name`, `address`, `district`, `lat`, `lng`, `reviews_count`, `permanently_closed` |
| `data/reviews/sanitized/kfc/*.parquet` | một review đã ẩn danh | `review_id`, `reviewer_hash`, `place_id`, `stars`, `text`, `published_at`, `service_type`, `meal_type`, `price_min_vnd`, `price_max_vnd`, `rating_food`, `recommended_dishes` |
| `data/reviews/manifest.jsonl` | một chi nhánh trong một lần cào | `place_id`, `run_id`, `status`, `n_reviews`, `scraped_at` |
| `data/processed/reviews_clean.parquet` | một review dùng được | như trên + `text_vi`, `text_norm`, `n_words` |
| `data/features/kfc/item_vectors.parquet` / `.csv` | một món | `item_id` + 23 cột tag (`loai:ga`, `vi:cay`, …) |
| `data/features/kfc/review_items.parquet` / `.csv` | một món trong một review | `review_id`, `reviewer_hash`, `item_id`, `source`, `matched_text`, `score`, `out_of_stock`, `weight` |
| `data/features/kfc/customers.parquet` / `.csv` | một khách | `reviewer_hash`, 23 cột `taste__*`, 12 cột hành vi, `is_train`. **Mô tả từng cột: [docs/customers_csv.md](docs/customers_csv.md)** |
| `data/features/kfc/customers_scaled.parquet` / `.csv` | một khách | như trên, đã chuẩn hóa (đầu vào bước 5) |
| `data/eval/kfc_extraction_sample.csv` | một review mẫu | `text_vi`, `predicted_items`, `true_items` (điền tay) |
| `data/models/kfc_features.joblib` | | `tag_space`, `scaler`, `feature_columns`, `menu`, `config` |

File `.parquet` không mở bằng Excel được; xuất sang CSV bằng:

```powershell
uv run python -c "import pandas as pd; pd.read_parquet('data/processed/reviews_clean.parquet').to_csv('data/processed/reviews_clean.csv', index=False, encoding='utf-8-sig')"
```

## Hạn chế đã thấy trên dữ liệu thật

- 5 sao chiếm 76% review sạch; có review cho biết chi nhánh tặng kem khi khách viết đánh giá, nên điểm sao bị lệch lên.
- Mỗi khách chỉ review một chi nhánh một lần, nên khách có nhiều review đều là khách đi nhiều chi nhánh; phần lớn khách chỉ có 1 review.
- Fuzzy match vẫn có vài lỗi lẻ (ví dụ "gà rán của" khớp sang "gà rán cay"), nhưng chỉ chiếm 6/1.775 lượt nhắc món.
- Tách món chưa hiểu ngữ cảnh: "không yêu cầu bạn tự chiên gà" vẫn bị tính là nhắc gà rán.
- Combo gọi theo giá ("combo 149k") không xác định được là combo nào.
- "mì ý" chung chung được gán cho Mì Ý Xúc Xích.

## Test

```powershell
uv run pytest
```
