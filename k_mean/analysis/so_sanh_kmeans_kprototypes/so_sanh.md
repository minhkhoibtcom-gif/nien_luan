# So sánh K-Prototypes (K = 6) và K-Means (K = 7)

206 khách của dữ liệu cụm khẩu vị (data/taste/); mỗi cách, mỗi K chạy 10 hạt giống, giữ lần có cost / inertia nhỏ nhất. Tạo bởi `so_sanh.py`.

## 1. Chỉ số đánh giá

| Tiêu chí | K-Prototypes (K = 6) | K-Means (K = 7) | Bên tốt hơn |
|---|---|---|---|
| Silhouette (Gower) ↑ | 0.427 | 0.5 | K-Means |
| Davies–Bouldin ↓ | 1.186 | 1.119 | K-Means |
| Calinski–Harabasz ↑ | 47.898 | 53.406 | K-Means |
| Độ ổn định (ARI 10 lần chạy) ↑ | 0.516 | 0.832 | K-Means |
| Cụm nhỏ nhất (khách) | 17 | 17 | Ngang nhau |
| Cụm nhỏ nhất (%) | 8.252 | 8.252 | Ngang nhau |
| Thời gian chạy (K = 2…10, mỗi K 10 lần, giây) | 39.2 | 2.1 | K-Means |
| Dữ liệu đầu vào | Số + phân loại dùng trực tiếp | Phải đổi cột phân loại sang one-hot | K-Prototypes |
| Giống nhau giữa hai cách chia (ARI) | 0.82 |  |  |


## 2. Các cụm

| Thuật toán | Cụm | Số khách | Tỷ lệ (%) | Số món TB | Nhóm món nổi bật | Món hay nhắc | Tag yêu thích | Ứng với cụm bên kia |
|---|---|---|---|---|---|---|---|---|
| K-Prototypes (K = 6) | Hội Hảo Ngọt | 64 | 31.1 | 2.2 | Gà rán truyền thống 66%, Tráng miệng 27% | Gà Giòn 59%, Bánh Trứng Nướng 17%, Kem Ốc Quế 11%, Gà Quay Nguyên Đùi 6% | tráng miệng, sốt ngọt |  |
| K-Prototypes (K = 6) | Hội Khoai Giòn | 51 | 24.8 | 2.5 | Khoai, gà viên, salad (ăn kèm) 48%, Gà rán truyền thống 43% | Gà Giòn 41%, Khoai Tây Chiên 31%, Bánh Trứng Nướng 6%, Khoai Tây Nghiền 4% | món ăn kèm, không thịt |  |
| K-Prototypes (K = 6) | Hội Mê Cay | 35 | 17.0 | 2.5 | Gà cay 44%, Gà rán truyền thống 34%, Khoai, gà viên, salad (ăn kèm) 10%, Tráng miệng 9% | Gà Giòn Cay 40%, Gà Giòn 31%, Khoai Tây Chiên 10%, Bánh Trứng Nướng 8% | vị cay, gà |  |
| K-Prototypes (K = 6) | Hội Mì Ý | 20 | 9.7 | 2.2 | Mì Ý 48%, Gà rán truyền thống 42% | Mì Ý Xúc Xích 44%, Gà Giòn 42%, Khoai Tây Chiên 5%, Mì Ý Gà Viên 2% | mì Ý, sốt ngọt, nhân gà |  |
| K-Prototypes (K = 6) | Hội Burger | 17 | 8.3 | 2.2 | Burger 47%, Gà rán truyền thống 29%, Tráng miệng 15% | Gà Giòn 29%, Burger Gà Sốt Mayo 16%, Burger Tôm 13%, Bánh Trứng Nướng 13% | nhân tôm, burger, vị cay |  |
| K-Prototypes (K = 6) | Hội Ăn Thả Ga | 19 | 9.2 | 4.5 | Gà rán truyền thống 30%, Cơm 24%, Khoai, gà viên, salad (ăn kèm) 13%, Gà cay 8% | Gà Giòn 23%, Cơm Gà Giòn 12%, Khoai Tây Chiên 12%, Gà Giòn Cay 9% | cơm |  |
| K-Means (K = 7) | Hội Hảo Ngọt | 37 | 18.0 | 2.3 | Gà rán truyền thống 49%, Tráng miệng 48% | Gà Giòn 41%, Bánh Trứng Nướng 29%, Kem Ốc Quế 19%, Gà Quay Nguyên Đùi 7% | tráng miệng, sốt ngọt, không thịt | Hội Hảo Ngọt (36), Hội Mê Cay (1) |
| K-Means (K = 7) | Hội Gà Rán Chính Hiệu | 28 | 13.6 | 2.1 | Gà rán truyền thống 86%, Nước uống 12% | Gà Giòn 81%, Pepsi 12%, Gà Quay Nguyên Đùi 5%, combo_nhom_2 2% | gà, vị truyền thống | Hội Hảo Ngọt (28) |
| K-Means (K = 7) | Hội Khoai Giòn | 51 | 24.8 | 2.5 | Khoai, gà viên, salad (ăn kèm) 48%, Gà rán truyền thống 43% | Gà Giòn 41%, Khoai Tây Chiên 31%, Bánh Trứng Nướng 6%, Khoai Tây Nghiền 4% | món ăn kèm, không thịt | Hội Khoai Giòn (51) |
| K-Means (K = 7) | Hội Mê Cay | 35 | 17.0 | 2.5 | Gà cay 44%, Gà rán truyền thống 35%, Khoai, gà viên, salad (ăn kèm) 10% | Gà Giòn Cay 40%, Gà Giòn 32%, Khoai Tây Chiên 9%, Bánh Trứng Nướng 7% | vị cay, gà | Hội Mê Cay (34), Hội Mì Ý (1) |
| K-Means (K = 7) | Hội Mì Ý | 18 | 8.7 | 2.1 | Mì Ý 48%, Gà rán truyền thống 44% | Mì Ý Xúc Xích 47%, Gà Giòn 45%, Khoai Tây Chiên 5%, combo_nhom_3 3% | mì Ý, sốt ngọt, nhân gà | Hội Mì Ý (18) |
| K-Means (K = 7) | Hội Burger | 17 | 8.3 | 2.2 | Burger 47%, Gà rán truyền thống 29%, Tráng miệng 15% | Gà Giòn 29%, Burger Gà Sốt Mayo 16%, Burger Tôm 13%, Bánh Trứng Nướng 13% | nhân tôm, burger, vị cay | Hội Burger (17) |
| K-Means (K = 7) | Hội Ăn Thả Ga | 20 | 9.7 | 4.4 | Gà rán truyền thống 29%, Cơm 25%, Khoai, gà viên, salad (ăn kèm) 13%, Gà cay 8% | Gà Giòn 23%, Cơm Gà Giòn 11%, Khoai Tây Chiên 11%, Gà Giòn Cay 9% | cơm | Hội Ăn Thả Ga (19), Hội Mì Ý (1) |


## 3. Đối chiếu cụm (số khách)

| K-Means / K-Prototypes | Hội Hảo Ngọt | Hội Khoai Giòn | Hội Mê Cay | Hội Mì Ý | Hội Burger | Hội Ăn Thả Ga |
|---|---|---|---|---|---|---|
| K-Means: Hội Hảo Ngọt | 36 | 0 | 1 | 0 | 0 | 0 |
| K-Means: Hội Gà Rán Chính Hiệu | 28 | 0 | 0 | 0 | 0 | 0 |
| K-Means: Hội Khoai Giòn | 0 | 51 | 0 | 0 | 0 | 0 |
| K-Means: Hội Mê Cay | 0 | 0 | 34 | 1 | 0 | 0 |
| K-Means: Hội Mì Ý | 0 | 0 | 0 | 18 | 0 | 0 |
| K-Means: Hội Burger | 0 | 0 | 0 | 0 | 17 | 0 |
| K-Means: Hội Ăn Thả Ga | 0 | 0 | 0 | 1 | 0 | 19 |


## 4. Chỉ số theo K

| Thuật toán | K | Silhouette (Gower) ↑ | Davies–Bouldin ↓ | Calinski–Harabasz ↑ | Độ ổn định (ARI 10 lần chạy) ↑ | Cụm nhỏ nhất (khách) | Cụm nhỏ nhất (%) |
|---|---|---|---|---|---|---|---|
| K-Prototypes | 2 | 0.233 | 2.14 | 33.031 | 0.239 | 77 | 37.379 |
| K-Prototypes | 3 | 0.25 | 1.918 | 32.803 | 0.256 | 30 | 14.563 |
| K-Prototypes | 4 | 0.322 | 1.52 | 38.522 | 0.348 | 17 | 8.252 |
| K-Prototypes | 5 | 0.336 | 1.282 | 42.413 | 0.406 | 12 | 5.825 |
| K-Prototypes | 6 | 0.427 | 1.186 | 47.898 | 0.516 | 17 | 8.252 |
| K-Prototypes | 7 | 0.424 | 1.148 | 55.404 | 0.623 | 12 | 5.825 |
| K-Prototypes | 8 | 0.463 | 1.022 | 63.951 | 0.769 | 11 | 5.34 |
| K-Prototypes | 9 | 0.513 | 0.861 | 70.93 | 0.741 | 10 | 4.854 |
| K-Prototypes | 10 | 0.512 | 0.853 | 73.149 | 0.78 | 4 | 1.942 |
| K-Means | 2 | 0.233 | 2.14 | 33.031 | 0.448 | 77 | 37.379 |
| K-Means | 3 | 0.31 | 1.923 | 32.35 | 0.401 | 53 | 25.728 |
| K-Means | 4 | 0.394 | 1.545 | 37.152 | 0.606 | 22 | 10.68 |
| K-Means | 5 | 0.431 | 1.324 | 42.842 | 0.662 | 17 | 8.252 |
| K-Means | 6 | 0.447 | 1.116 | 48.738 | 0.786 | 13 | 6.311 |
| K-Means | 7 | 0.5 | 1.119 | 53.406 | 0.832 | 17 | 8.252 |
| K-Means | 8 | 0.505 | 1.01 | 63.48 | 0.948 | 11 | 5.34 |
| K-Means | 9 | 0.521 | 0.902 | 70.787 | 0.964 | 10 | 4.854 |
| K-Means | 10 | 0.523 | 0.837 | 72.309 | 0.902 | 4 | 1.942 |


## Biểu đồ

![1_chi_so_theo_k.png](bieu_do/1_chi_so_theo_k.png)

![2_chi_so_hai_mo_hinh.png](bieu_do/2_chi_so_hai_mo_hinh.png)

![3_kich_thuoc_cum.png](bieu_do/3_kich_thuoc_cum.png)

![4_ho_so_cum.png](bieu_do/4_ho_so_cum.png)

![5_doi_chieu_cum.png](bieu_do/5_doi_chieu_cum.png)

