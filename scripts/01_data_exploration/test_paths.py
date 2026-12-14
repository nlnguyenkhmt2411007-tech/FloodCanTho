"""
FloodCanTho - Kiem tra module quan ly duong dan.
"""

from config.paths import (
    ROOT,
    RAW_DATA_DIR,
    PROCESSED_DATA_DIR,
    MODEL_DIR,
    REPORT_DIR,
)

print("===== KIEM TRA MODULE CONFIG =====")

print("Project root:", ROOT)
print("Raw data:", RAW_DATA_DIR)
print("Processed data:", PROCESSED_DATA_DIR)
print("Models:", MODEL_DIR)
print("Reports:", REPORT_DIR)

print("\n===== DANH SACH FILE TIFF =====")

tif_files = sorted(RAW_DATA_DIR.glob("*.tif"))

for file in tif_files:
    print(file.name)

print("\nTong so file TIFF:", len(tif_files))

print("\nHOAN THANH KIEM TRA")