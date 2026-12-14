# FloodCanTho

## 1. Giới thiệu

FloodCanTho là đồ án nghiên cứu ứng dụng Machine Learning
và hệ thống thông tin địa lý (GIS) trong phân tích ngập
tại một khu vực nghiên cứu thuộc thành phố Cần Thơ.

Hệ thống khai thác dữ liệu GeoTIFF mô phỏng ngập,
xử lý dữ liệu không gian, huấn luyện các mô hình
Machine Learning và trực quan hóa kết quả trên bản đồ web.

## 2. Mục tiêu

- Phân tích dữ liệu raster mô phỏng ngập.
- Trích xuất dữ liệu pixel thành dữ liệu dạng bảng.
- Tiền xử lý dữ liệu phục vụ Machine Learning.
- Huấn luyện và đánh giá các thuật toán phân loại.
- Xây dựng API tra cứu độ sâu và phân loại ngập.
- Trực quan hóa dữ liệu trên bản đồ tương tác.
- Phân tích mức độ ngập trên tuyến đường giao thông.

## 3. Nguồn dữ liệu

Bộ dữ liệu:
Flood modelling simulations for Can Tho city, Vietnam.

Tác giả: Zhao, J.H.; Liang, Q.H. (2022).

Đơn vị công bố:
NERC EDS Environmental Information Data Centre (EIDC).

DOI:
https://doi.org/10.5285/585ce4f2-0070-490f-adb2-ed7f1207605b

Giấy phép: Open Government Licence v3.

Contains data supplied by UK Centre for Ecology & Hydrology.

Dữ liệu gồm các kịch bản ngập mô phỏng bằng HiPIMS
theo chu kỳ lặp 2, 5, 10, 20, 50 và 100 năm.

Dữ liệu giao thông được thu thập từ OpenStreetMap.

Thông tin chi tiết: [DATA_SOURCE.md](DATA_SOURCE.md).

## 4. Công nghệ sử dụng

### Backend

- Python
- FastAPI
- Uvicorn
- Rasterio
- NumPy
- Pandas
- Scikit-learn
- Joblib

### Frontend

- React
- TypeScript
- Vite
- Tailwind CSS
- Leaflet

### Xử lý dữ liệu địa lý

- GeoTIFF
- GeoJSON
- GeoPandas
- Shapely
- PyProj
- OSMnx
- OpenStreetMap

## 5. Cấu trúc dự án

    FloodCanTho/
    |
    |-- backend/
    |-- frontend/
    |-- config/
    |-- data/
    |   |-- raw/
    |   |-- processed/
    |-- models/
    |-- scripts/
    |   |-- 01_data_exploration/
    |   |-- 02_preprocessing/
    |   |-- 03_training/
    |   |-- 04_evaluation/
    |   |-- 05_visualization/
    |   |-- 06_tiff_experiments/
    |-- reports/
    |-- results_tiff/
    |-- tools/
    |   |-- geospatial/
    |   |-- maintenance/
    |-- docs/
    |-- archive/
    |-- backups/
    |-- cache/
    |-- DATA_SOURCE.md
    |-- README.md

## 6. Chức năng các thư mục

| Thư mục | Chức năng |
|---|---|
| backend | API và xử lý nghiệp vụ |
| frontend | Giao diện website |
| config | Cấu hình đường dẫn tập trung |
| data/raw | Dữ liệu gốc |
| data/processed | Dữ liệu đã xử lý |
| models | Mô hình Machine Learning |
| scripts | Mã nguồn nghiên cứu |
| reports | Kết quả đánh giá Machine Learning |
| results_tiff | Kết quả phân tích và thực nghiệm TIFF |
| tools | Công cụ hỗ trợ |
| docs | Tài liệu kỹ thuật |
| archive | Mã nguồn và công cụ cũ |
| backups | Bản sao lưu |
| cache | Dữ liệu bộ nhớ đệm |

## 7. Quy trình xử lý dữ liệu

1. Đọc dữ liệu GeoTIFF.
2. Kiểm tra hệ tọa độ, kích thước và giá trị NoData.
3. Xác định tọa độ tâm pixel.
4. Trích xuất giá trị độ sâu ngập.
5. Chuyển đổi dữ liệu sang dạng bảng.
6. Tạo nhãn phân loại và chuẩn bị tập dữ liệu.
7. Huấn luyện các mô hình Machine Learning.
8. Đánh giá và phân tích kết quả.
9. Tích hợp mô hình vào Backend.
10. Trực quan hóa kết quả trên Frontend.

## 8. Machine Learning

### Các mô hình được triển khai

- Random Forest Classifier.
- Decision Tree Classifier.
- Extra Trees Classifier.

### Đặc trưng đầu vào

| Đặc trưng | Ý nghĩa |
|---|---|
| x_3857 | Tọa độ X của tâm pixel |
| y_3857 | Tọa độ Y của tâm pixel |
| return_period_years | Chu kỳ lặp của kịch bản ngập |

Tọa độ đầu vào của mô hình sử dụng hệ EPSG:3857.

### Bài toán phân loại

- Lớp 0: Độ sâu dưới ngưỡng 0,30 m.
- Lớp 1: Độ sâu từ ngưỡng 0,30 m trở lên.

Ngưỡng xác suất phân loại: 0,50.

Các ngưỡng trên là quy ước sử dụng trong nghiên cứu,
không phải tiêu chuẩn an toàn giao thông chính thức.

### File mô hình triển khai

- random_forest_classifier_v2.joblib
- decision_tree_classifier_v2.joblib
- extra_trees_classifier_v2.joblib

Random Forest V2 là mô hình mặc định trong API.

## 9. Backend API

| Phương thức | Đường dẫn khai báo | Chức năng |
|---|---|---|
| GET | / | Thông tin hệ thống |
| GET | /api/health | Kiểm tra Backend |
| POST | /api/predict | Tra cứu dữ liệu ngập từ raster |
| GET | /api/flood-points | Dữ liệu điểm ngập |
| POST | /api/ml-predict | Phân loại bằng ML |
| POST | /route-flood-analysis | Phân tích ngập tuyến đường |
| GET | /places/search | Tìm kiếm địa điểm |
| GET | /route | Tìm kiếm tuyến đường |

## 10. Hướng dẫn khởi động

### Backend

Tại thư mục gốc của dự án:

    .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

    .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

Swagger UI:

http://127.0.0.1:8000/docs

### Frontend

Mở Terminal riêng:

    cd frontend
    npm install
    npm run dev

Địa chỉ truy cập theo cấu hình dự án:

http://localhost:3000

Các lệnh khởi động cần được kiểm thử trên môi trường
thực tế sau khi tái cấu trúc dự án.

## 11. Kết quả nghiên cứu

- [Kết quả đánh giá Machine Learning](reports/README.md).
- [Kết quả phân tích và thực nghiệm TIFF](results_tiff/README.md).

Các phiên bản kết quả được giữ riêng nhằm phục vụ
việc đối chiếu và tái lập quá trình nghiên cứu.

## 12. Giới hạn nghiên cứu

- Dữ liệu đầu vào là dữ liệu ngập mô phỏng.
- Phạm vi nghiên cứu không bao phủ toàn bộ thành phố Cần Thơ.
- Kết quả Machine Learning ước lượng lớp ngập từ dữ liệu mô phỏng.
- Hệ thống không phải công cụ dự báo ngập thời gian thực.
- Không sử dụng kết quả phân loại như bảo đảm an toàn giao thông.
- Cần đánh giá khả năng tổng quát hóa mô hình theo không gian.

