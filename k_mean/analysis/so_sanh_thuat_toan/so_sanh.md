# Chọn K và so sánh thuật toán phân cụm

206 khách của dữ liệu cụm khẩu vị (data/taste/). Tạo bởi `so_sanh.py`.

## 1. Chỉ số theo K (K-Means)

| K | Inertia (Elbow) ↓ | Silhouette (Gower) ↑ | Davies–Bouldin ↓ | Calinski–Harabasz ↑ | Độ ổn định (ARI) ↑ | Cụm nhỏ nhất (khách) | Cụm nhỏ nhất (%) | Inertia giảm so với K-1 (%) |
|---|---|---|---|---|---|---|---|---|
| 2 | 1717.435 | 0.276 | 2.14 | 33.031 | 0.339 | 77 | 37.379 |  |
| 3 | 1476.967 | 0.391 | 1.812 | 32.952 | 0.475 | 43 | 20.874 | 14.002 |
| 4 | 1264.719 | 0.44 | 1.545 | 36.553 | 0.497 | 17 | 8.252 | 14.371 |
| 5 | 1044.853 | 0.513 | 1.324 | 42.842 | 0.742 | 17 | 8.252 | 17.385 |
| 6 | 875.529 | 0.531 | 1.113 | 48.864 | 0.8 | 12 | 5.825 | 16.206 |
| 7 | 728.955 | 0.603 | 1.121 | 53.523 | 0.875 | 17 | 8.252 | 16.741 |
| 8 | 588.553 | 0.622 | 1.01 | 63.48 | 0.965 | 11 | 5.34 | 19.261 |
| 9 | 490.734 | 0.643 | 0.871 | 70.878 | 0.979 | 10 | 4.854 | 16.62 |
| 10 | 441.196 | 0.641 | 0.845 | 72.83 | 0.939 | 4 | 1.942 | 10.095 |

## 2. So sánh thuật toán

| Thuật toán | Số cụm | Silhouette (Gower) ↑ | Davies–Bouldin ↓ | Calinski–Harabasz ↑ | Độ ổn định (ARI) ↑ | Cụm nhỏ nhất (khách) | Cụm lớn nhất (%) | Điểm nhiễu (khách) | Giống K-Means K=7 (ARI) | Thời gian (giây) | Ghi chú |
|---|---|---|---|---|---|---|---|---|---|---|---|
| K-Means (K = 7) – đang dùng | 7 | 0.603 | 1.121 | 53.523 | 0.875 | 17 | 24.757 | 0 | 1.0 | 0.175 | Nhanh, tâm cụm dễ giải thích, xếp khách mới bằng tâm gần nhất |
| Mini-batch K-Means (K = 7, b = 32) | 7 | 0.61 | 1.039 | 52.992 | 0.74 | 16 | 25.243 | 0 | 0.948 | 0.664 | Mỗi vòng chỉ dùng một lô nhỏ khách để cập nhật tâm; nhanh trên dữ liệu lớn |
| K-Prototypes (K = 7) | 7 | 0.517 | 1.129 | 55.652 | 0.594 | 11 | 26.699 | 0 | 0.756 | 3.555 | Dùng thẳng cột phân loại; chậm, kém ổn định hơn |
| Hierarchical Ward (K = 7) | 7 | 0.549 | 1.309 | 48.639 | tất định | 18 | 23.786 | 0 | 0.795 | 0.007 | Tất định; không có tâm để xếp khách mới, phải huấn luyện lại |
| Hierarchical average + Gower (K = 7) | 7 | 0.45 | 1.037 | 31.73 | tất định | 1 | 53.883 | 0 | 0.449 | 0.002 | Xử lý được dữ liệu hỗn hợp; dễ dồn khách vào một cụm lớn |
| Gaussian Mixture (K = 7) | 7 | 0.574 | 1.196 | 50.151 | 0.85 | 17 | 23.301 | 0 | 0.846 | 0.216 | Cụm mềm (xác suất); nhiều tham số so với 206 khách |
| DBSCAN (eps = 1.38, min_samples = 5) | 10 | 0.935 | 0.261 | 1228.184 | tất định | 5 | 16.019 | 66 | 0.422 | 0.0 | Không cần K nhưng nhạy eps; bỏ một phần khách thành nhiễu |

![](bieu_do/1_chon_k.png)

![](bieu_do/2_so_sanh_thuat_toan.png)

![](bieu_do/3_kich_thuoc_cum.png)
