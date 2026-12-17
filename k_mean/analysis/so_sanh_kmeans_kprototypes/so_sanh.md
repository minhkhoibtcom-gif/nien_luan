# So sánh K-Prototypes (K = 6) và K-Means (K = 7)

206 khách của dữ liệu cụm khẩu vị (data/taste/); mỗi cách, mỗi K chạy 10 hạt giống, giữ lần có cost / inertia nhỏ nhất. Tạo bởi `so_sanh.py`.

## 1. Chỉ số đánh giá

| Tiêu chí | K-Prototypes (K = 6) | K-Means (K = 7) | Bên tốt hơn |
|---|---|---|---|
| Silhouette (Gower) ↑ | 0.498 | 0.603 | K-Means |
| Davies–Bouldin ↓ | 1.25 | 1.121 | K-Means |
| Calinski–Harabasz ↑ | 47.697 | 53.523 | K-Means |
| Độ ổn định (ARI 10 lần chạy) ↑ | 0.488 | 0.875 | K-Means |
| Cụm nhỏ nhất (khách) | 17 | 17 | Ngang nhau |
| Cụm nhỏ nhất (%) | 8.252 | 8.252 | Ngang nhau |
| Thời gian chạy (K = 2…10, mỗi K 10 lần, giây) | 36.0 | 1.9 | K-Means |
| Dữ liệu đầu vào | Số + phân loại dùng trực tiếp | Phải đổi cột phân loại sang one-hot | K-Prototypes |
| Giống nhau giữa hai cách chia (ARI) | 0.78 |  |  |


## 2. Các cụm

| Thuật toán | Cụm | Số khách | Tỷ lệ (%) | Số món TB | Nhóm món nổi bật | Món hay nhắc | Tag yêu thích | Ứng với cụm bên kia |
|---|---|---|---|---|---|---|---|---|
| K-Prototypes (K = 6) | Hội Hảo Ngọt | 63 | 30.6 | 2.2 | Gà rán truyền thống 67%, Tráng miệng 27% | Gà Giòn 60%, Bánh Trứng Nướng 17%, Kem Ốc Quế 10%, Gà Quay Nguyên Đùi 7% | tráng miệng, sốt ngọt |  |
| K-Prototypes (K = 6) | Hội Khoai Giòn | 50 | 24.3 | 2.4 | Khoai, gà viên, salad (ăn kèm) 48%, Gà rán truyền thống 44% | Gà Giòn 41%, Khoai Tây Chiên 31%, Bánh Trứng Nướng 7%, Khoai Tây Nghiền 4% | món ăn kèm, không thịt |  |
| K-Prototypes (K = 6) | Hội Mê Cay | 30 | 14.6 | 2.2 | Gà cay 47%, Gà rán truyền thống 35%, Khoai, gà viên, salad (ăn kèm) 8% | Gà Giòn Cay 44%, Gà Giòn 33%, Khoai Tây Chiên 9%, Bánh Trứng Nướng 6% | vị cay, gà |  |
| K-Prototypes (K = 6) | Hội Mì Ý | 20 | 9.7 | 2.2 | Mì Ý 48%, Gà rán truyền thống 42% | Mì Ý Xúc Xích 44%, Gà Giòn 42%, Khoai Tây Chiên 5%, Mì Ý Gà Viên 2% | mì Ý, sốt ngọt, nhân gà |  |
| K-Prototypes (K = 6) | Hội Burger | 17 | 8.3 | 2.2 | Burger 47%, Gà rán truyền thống 29%, Tráng miệng 15% | Gà Giòn 29%, Burger Gà Sốt Mayo 16%, Burger Tôm 13%, Bánh Trứng Nướng 13% | nhân tôm, burger, vị cay |  |
| K-Prototypes (K = 6) | Hội Ăn Thả Ga | 26 | 12.6 | 4.5 | Gà rán truyền thống 31%, Cơm 18%, Khoai, gà viên, salad (ăn kèm) 17%, Tráng miệng 11%, Gà cay 11% | Gà Giòn 24%, Khoai Tây Chiên 14%, Gà Giòn Cay 12%, Cơm Gà Giòn 9% | cơm, vị cay |  |
| K-Means (K = 7) | Hội Hảo Ngọt | 37 | 18.0 | 2.3 | Gà rán truyền thống 49%, Tráng miệng 48% | Gà Giòn 41%, Bánh Trứng Nướng 29%, Kem Ốc Quế 19%, Gà Quay Nguyên Đùi 7% | tráng miệng, sốt ngọt, không thịt | Hội Hảo Ngọt (35), Hội Ăn Thả Ga (2) |
| K-Means (K = 7) | Hội Gà Rán Chính Hiệu | 28 | 13.6 | 2.1 | Gà rán truyền thống 86%, Nước uống 12% | Gà Giòn 81%, Pepsi 12%, Gà Quay Nguyên Đùi 5%, combo_nhom_2 2% | gà, vị truyền thống | Hội Hảo Ngọt (28) |
| K-Means (K = 7) | Hội Khoai Giòn | 51 | 24.8 | 2.5 | Khoai, gà viên, salad (ăn kèm) 48%, Gà rán truyền thống 43% | Gà Giòn 41%, Khoai Tây Chiên 31%, Bánh Trứng Nướng 6%, Khoai Tây Nghiền 4% | món ăn kèm, không thịt | Hội Khoai Giòn (50), Hội Ăn Thả Ga (1) |
| K-Means (K = 7) | Hội Mê Cay | 34 | 16.5 | 2.4 | Gà cay 45%, Gà rán truyền thống 35%, Khoai, gà viên, salad (ăn kèm) 9% | Gà Giòn Cay 41%, Gà Giòn 33%, Khoai Tây Chiên 9%, Bánh Trứng Nướng 6% | vị cay, gà | Hội Mê Cay (30), Hội Ăn Thả Ga (3), Hội Mì Ý (1) |
| K-Means (K = 7) | Hội Mì Ý | 19 | 9.2 | 2.1 | Mì Ý 48%, Gà rán truyền thống 42% | Mì Ý Xúc Xích 45%, Gà Giòn 42%, Khoai Tây Chiên 5%, Mì Ý Gà Viên 2% | mì Ý, sốt ngọt, nhân gà | Hội Mì Ý (19) |
| K-Means (K = 7) | Hội Burger | 17 | 8.3 | 2.2 | Burger 47%, Gà rán truyền thống 29%, Tráng miệng 15% | Gà Giòn 29%, Burger Gà Sốt Mayo 16%, Burger Tôm 13%, Bánh Trứng Nướng 13% | nhân tôm, burger, vị cay | Hội Burger (17) |
| K-Means (K = 7) | Hội Ăn Thả Ga | 20 | 9.7 | 4.6 | Gà rán truyền thống 31%, Cơm 23%, Khoai, gà viên, salad (ăn kèm) 14%, Gà cay 9%, Tráng miệng 8% | Gà Giòn 23%, Khoai Tây Chiên 12%, Cơm Gà Giòn 11%, Gà Giòn Cay 10% | cơm | Hội Ăn Thả Ga (20) |


## 3. Đối chiếu cụm (số khách)

| K-Means / K-Prototypes | Hội Hảo Ngọt | Hội Khoai Giòn | Hội Mê Cay | Hội Mì Ý | Hội Burger | Hội Ăn Thả Ga |
|---|---|---|---|---|---|---|
| K-Means: Hội Hảo Ngọt | 35 | 0 | 0 | 0 | 0 | 2 |
| K-Means: Hội Gà Rán Chính Hiệu | 28 | 0 | 0 | 0 | 0 | 0 |
| K-Means: Hội Khoai Giòn | 0 | 50 | 0 | 0 | 0 | 1 |
| K-Means: Hội Mê Cay | 0 | 0 | 30 | 1 | 0 | 3 |
| K-Means: Hội Mì Ý | 0 | 0 | 0 | 19 | 0 | 0 |
| K-Means: Hội Burger | 0 | 0 | 0 | 0 | 17 | 0 |
| K-Means: Hội Ăn Thả Ga | 0 | 0 | 0 | 0 | 0 | 20 |


## 4. Chỉ số theo K

| Thuật toán | K | Silhouette (Gower) ↑ | Davies–Bouldin ↓ | Calinski–Harabasz ↑ | Độ ổn định (ARI 10 lần chạy) ↑ | Cụm nhỏ nhất (khách) | Cụm nhỏ nhất (%) |
|---|---|---|---|---|---|---|---|
| K-Prototypes | 2 | 0.276 | 2.14 | 33.031 | 0.247 | 77 | 37.379 |
| K-Prototypes | 3 | 0.351 | 1.958 | 31.709 | 0.184 | 38 | 18.447 |
| K-Prototypes | 4 | 0.38 | 1.535 | 38.292 | 0.379 | 17 | 8.252 |
| K-Prototypes | 5 | 0.453 | 1.419 | 41.683 | 0.405 | 17 | 8.252 |
| K-Prototypes | 6 | 0.498 | 1.25 | 47.697 | 0.488 | 17 | 8.252 |
| K-Prototypes | 7 | 0.517 | 1.129 | 55.652 | 0.594 | 11 | 5.34 |
| K-Prototypes | 8 | 0.576 | 1.022 | 63.814 | 0.676 | 11 | 5.34 |
| K-Prototypes | 9 | 0.637 | 0.872 | 71.107 | 0.759 | 10 | 4.854 |
| K-Prototypes | 10 | 0.632 | 0.853 | 73.149 | 0.796 | 4 | 1.942 |
| K-Means | 2 | 0.276 | 2.14 | 33.031 | 0.339 | 77 | 37.379 |
| K-Means | 3 | 0.391 | 1.812 | 32.952 | 0.475 | 43 | 20.874 |
| K-Means | 4 | 0.44 | 1.545 | 36.553 | 0.497 | 17 | 8.252 |
| K-Means | 5 | 0.513 | 1.324 | 42.842 | 0.742 | 17 | 8.252 |
| K-Means | 6 | 0.531 | 1.113 | 48.864 | 0.8 | 12 | 5.825 |
| K-Means | 7 | 0.603 | 1.121 | 53.523 | 0.875 | 17 | 8.252 |
| K-Means | 8 | 0.622 | 1.01 | 63.48 | 0.965 | 11 | 5.34 |
| K-Means | 9 | 0.643 | 0.871 | 70.878 | 0.979 | 10 | 4.854 |
| K-Means | 10 | 0.641 | 0.845 | 72.83 | 0.939 | 4 | 1.942 |


## Biểu đồ

![1_chi_so_theo_k.png](bieu_do/1_chi_so_theo_k.png)

![2_chi_so_hai_mo_hinh.png](bieu_do/2_chi_so_hai_mo_hinh.png)

![3_kich_thuoc_cum.png](bieu_do/3_kich_thuoc_cum.png)

![4_ho_so_cum.png](bieu_do/4_ho_so_cum.png)

![5_doi_chieu_cum.png](bieu_do/5_doi_chieu_cum.png)

