# Hệ thống phân khúc khách hàng và gợi ý món cho chuỗi F&B

## 1. Tổng quan

**Mục tiêu:** phân khúc khách hàng của một chuỗi đồ ăn nhanh tại Việt Nam bằng thuật toán phân cụm, từ đó gợi ý món ăn hoặc đồ uống phù hợp cho từng khách, kể cả món mới chưa có dữ liệu.

**Phạm vi:**
- Một chuỗi đồ ăn nhanh lớn (dự kiến: Lotteria, KFC hoặc Jollibee).
- Một khu vực địa lý cụ thể (ví dụ một thành phố hoặc một số quận).
- Ngôn ngữ dữ liệu: tiếng Việt.

**Lý do dùng dữ liệu review:** không có dataset công khai nào tại Việt Nam chứa giao dịch F&B gắn với từng khách hàng (customer_id + món + tiền). Review trên Google Maps là nguồn công khai gần nhất: mỗi review gắn với một người dùng, có số sao, nội dung (thường nhắc tên món) và thông tin giá mỗi người.

## 2. Nguồn dữ liệu

### 2.1. Review Google Maps (cào bằng Apify)

- **Công cụ:** một actor Google Maps Reviews Scraper trên Apify.
- **Đầu vào:** danh sách chi nhánh của chuỗi trong khu vực đã chọn (URL, Place ID hoặc tìm theo tên).
- **Trường cần lấy:**

| Trường | Mục đích |
|---|---|
| Reviewer ID / link hồ sơ | Định danh khách (sẽ băm ẩn danh) |
| Place ID, tên chi nhánh, địa chỉ | Định danh chi nhánh |
| Số sao tổng | Mức hài lòng |
| Điểm từng khía cạnh (đồ ăn, dịch vụ, không khí) | Feature bổ sung |
| Nội dung review | Tách tên món |
| Giá mỗi người | Ước lượng chi tiêu |
| Loại bữa ăn, hình thức (tại chỗ, mang đi, giao hàng) | Feature bổ sung |
| Ngày đăng | Tính độ mới, lọc theo thời gian |

### 2.2. Menu của chuỗi

- Lấy từ website hoặc app chính thức của chuỗi, hoặc trang công khai trên ShopeeFood/GrabFood.
- Nhập thủ công (menu khoảng 50–150 món): tên món, giá, mô tả, **tag**.
- Kèm bảng **tên gọi khác** của từng món để tách món từ review chính xác hơn.

## 3. Pipeline huấn luyện (offline)

### Bước 1: Thu thập và làm sạch

- Cào review của tất cả chi nhánh trong khu vực.
- **Băm reviewer ID ngay khi lưu**; không lưu tên, ảnh đại diện, link hồ sơ.
- Bỏ review trùng, review không có nội dung, review quá ngắn.
- Chuẩn hóa văn bản: viết thường, chuẩn hóa dấu, bỏ ký tự thừa.

### Bước 2: Gắn tag cho món

- Mỗi món có 3–6 tag, chia theo nhóm:
  - **Loại món:** gà rán, burger, cơm, mì Ý, khoai/ăn kèm, nước, tráng miệng
  - **Đạm:** gà, bò, tôm, cá, không có
  - **Vị:** cay, phô mai, sốt ngọt, truyền thống
  - **Hình thức:** món lẻ, combo 1 người, combo nhóm
  - **Giá:** rẻ, trung bình, cao
- Biểu diễn mỗi món bằng vector multi-hot.
- Giảm trọng số tag quá phổ biến (kiểu IDF), sau đó chuẩn hóa L2 từng món.
- **Cố định bộ tag từ đầu**; hạn chế thêm tag mới về sau.

### Bước 3: Tách món từ review

- So khớp tên món và tên gọi khác với nội dung review bằng fuzzy matching (rapidfuzz, ngưỡng khoảng 85–90).
- Chuyển số sao thành trọng số:

| Sao | Trọng số |
|---|---|
| 5 | +2 |
| 4 | +1 |
| 3 | 0 |
| 1–2 | −1 |

- Phiên bản sau: dùng sentiment theo câu (ví dụ PhoBERT) để gán khen/chê riêng cho từng món khi một review nhắc nhiều món.
- Kiểm tra tay 100–200 review ngẫu nhiên để đo độ chính xác của bước tách món.

### Bước 4: Vector khẩu vị khách hàng

- Vector khách = tổng (trọng số × vector tag của món) / tổng |trọng số|.
- Có thể ghép thêm feature hành vi: giá mỗi người trung bình, tỷ lệ combo, số review, điểm khía cạnh.
- Chuẩn hóa bằng StandardScaler.
- **Chỉ dùng khách có từ 2 món được nhắc trở lên để huấn luyện.** Khách ít dữ liệu hơn vẫn được gán cụm sau.

### Bước 5: Phân cụm

- Mô hình: K-Means (hoặc GMM nếu cần xác suất thuộc cụm).
- Chọn k (khoảng 4–8) dựa trên silhouette, Davies–Bouldin và khả năng diễn giải.
- Đặt tên cụm theo các tag nổi bật nhất của tâm cụm so với trung bình chung (ví dụ "Nhóm bạn mê cay", "Gia đình có trẻ nhỏ").
- Kiểm tra độ ổn định với nhiều random seed; trực quan hóa bằng PCA/UMAP.

### Bước 6: Hàm chấm điểm gợi ý

Với khách u thuộc cụm c và món i:

> score(u, i) = α · cos(vector khách, vector món) + β · cos(tâm cụm, vector món) + γ · độ phổ biến của món trong cụm

- Giá trị khởi đầu: α = 0,4; β = 0,3; γ = 0,3, tinh chỉnh khi đánh giá.
- Loại các món khách đã chê.
- Lưu toàn bộ thành phần (bộ tag, IDF, scaler, mô hình K-Means, tâm cụm, bảng độ phổ biến) bằng joblib.

### Bước 7: Đánh giá

- **Leave-one-out:** giấu 1 món được khen của mỗi khách, kiểm tra món đó có nằm trong top 5 gợi ý không.
- **Chỉ số:** Hit@5, NDCG@5.
- **Baseline:** món phổ biến nhất toàn chuỗi; gợi ý ngẫu nhiên.
- **Ablation:** chỉ dùng cụm, chỉ dùng cá nhân, kết hợp.
- **Mô phỏng món mới:** loại hẳn một món khỏi dữ liệu huấn luyện, kiểm tra món đó có được gợi ý đúng cho người đã khen nó không.

## 4. Ứng dụng trên web (online)

### Kiến trúc

- **Offline:** huấn luyện định kỳ (ví dụ hằng tháng) → xuất file model.
- **Online:** API (ví dụ FastAPI) nạp model khi khởi động và trả gợi ý theo thời gian thực.
- Pipeline tạo vector khách trên web phải **giống hệt** lúc huấn luyện.

### Luồng xử lý

| Tình huống | Cách xử lý |
|---|---|
| **Khách có lịch sử** | Đơn hàng: mỗi lần đặt món tính +1; review có sao: dùng bảng trọng số (ưu tiên hơn đơn hàng). Tạo vector → gán cụm → chấm điểm menu → trả top 5 kèm lý do ("Vì bạn thích món cay") |
| **Khách mới** | Hỏi nhanh sở thích theo tag khi đăng ký để gán cụm; hoặc gợi ý món phổ biến rồi cá nhân hóa sau 1–2 đơn |
| **Món mới** | Admin chọn tag cho món → món có vector ngay → được chấm điểm cho mọi khách mà không cần huấn luyện lại. Dành 1/5 vị trí gợi ý cho món mới |
| **Phản hồi** | Ghi log hiển thị, bấm, đặt món; cập nhật độ phổ biến trong cụm; theo dõi tỷ lệ bấm và tỷ lệ đặt theo cụm |

Dữ liệu lịch sử trên web giai đoạn đầu có thể lấy từ review đã cào hoặc dữ liệu giả lập.

### Hướng mở rộng

- Bổ sung embedding văn bản (ví dụ multilingual-e5) cho tên và mô tả món, kết hợp với điểm từ tag.
- Dùng multi-armed bandit (epsilon-greedy, Thompson sampling) để cân bằng giữa gợi ý món mới và món đã biết hiệu quả.
- Huấn luyện lại trên dữ liệu đơn hàng thật khi web có đủ người dùng.

## 5. Pháp lý và đạo đức dữ liệu

- Điều khoản của Google không cho phép tự cào Google Maps; dùng dịch vụ bên thứ ba là vùng xám pháp lý. Dữ liệu chỉ dùng cho mục đích học tập và nghiên cứu, không bán lại hay công bố thô.
- Review là dữ liệu cá nhân: băm ID, không lưu tên, ảnh, link hồ sơ; không cố nhận diện người dùng.
- Ghi rõ nguồn dữ liệu, thời gian thu thập và phạm vi trong báo cáo.

## 6. Hạn chế đã biết

- Gợi ý dựa trên **sở thích suy ra từ review**, không phải lịch sử mua hàng thật.
- Nhiều review không nhắc món cụ thể; nhiều khách chỉ review một lần.
- Người viết review không đại diện cho toàn bộ khách của chuỗi.
- "Giá mỗi người" do khách tự chọn theo khoảng, không phải số tiền chính xác.
- Chất lượng gợi ý phụ thuộc vào độ chính xác của bước tách món và chất lượng bộ tag.

## 7. Việc tiếp theo

- [ ] Chọn chuỗi và khu vực
- [ ] Chạy thử Apify trên vài chi nhánh, kiểm tra các trường thực tế trả về (đặc biệt giá mỗi người và món được nhắc)
- [ ] Lập menu, bộ tag và bảng tên gọi khác
- [ ] Viết bước tách món từ review và đo độ chính xác
- [ ] Huấn luyện phân cụm và đánh giá
- [ ] Xây API và tích hợp vào web