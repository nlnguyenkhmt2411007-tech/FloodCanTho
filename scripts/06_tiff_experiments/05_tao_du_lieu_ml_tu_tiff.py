
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

# ============================================================
# 1. CAU HINH
# ============================================================

from config.paths import ROOT

INPUT_DIR = ROOT / "data" / "raw"
OUTPUT_DIR = ROOT / "results_tiff" / "ml_preprocessing"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

SCENARIOS = {
    "2years.tif": 2,
    "5years.tif": 5,
    "10years.tif": 10,
    "20years.tif": 20,
    "50years.tif": 50,
    "100years.tif": 100,
}

# Nguong phan loai theo bao cao
THRESHOLD_NO_FLOOD = 0.05
THRESHOLD_HEAVY_FLOOD = 0.30

# So dong ghi moi lan, tranh tao DataFrame qua lon
CHUNK_ROWS = 256

COLUMNS = [
    "x_3857",
    "y_3857",
    "return_period_years",
    "flood_depth",
    "flood_label",
]

statistics = []

print("=" * 65)
print("TIEN XU LY DU LIEU TIFF THANH BANG HOC MAY")
print("=" * 65)

# ============================================================
# 2. DOC TUNG KICH BAN
# ============================================================

for filename, return_period in SCENARIOS.items():

    input_path = INPUT_DIR / filename

    if not input_path.exists():
        raise FileNotFoundError(
            f"Khong tim thay file: {input_path}"
        )

    output_path = (
        OUTPUT_DIR / f"ml_{return_period}years.csv"
    )

    print(f"\nDang xu ly: {filename}")

    total_pixels = 0
    valid_pixels = 0
    invalid_pixels = 0

    label_counts = {
        0: 0,
        1: 0,
        2: 0,
    }

    # Ghi CSV moi cho moi kich ban
    first_write = True

    with rasterio.open(input_path) as src:

        if src.count != 1:
            raise ValueError(
                f"{filename} khong phai raster 1 band"
            )

        if src.crs is None or src.crs.to_epsg() != 3857:
            raise ValueError(
                f"{filename} khong su dung EPSG:3857"
            )

        # Xu ly theo tung khoi hang
        for row_start in range(
            0, src.height, CHUNK_ROWS
        ):

            row_count = min(
                CHUNK_ROWS,
                src.height - row_start
            )

            window = rasterio.windows.Window(
                col_off=0,
                row_off=row_start,
                width=src.width,
                height=row_count,
            )

            raster = src.read(
                1,
                window=window,
                masked=True
            )

            raw = raster.data

            valid_mask = (
                ~np.ma.getmaskarray(raster)
                & np.isfinite(raw)
            )

            total_pixels += raw.size

            count_valid = int(
                np.count_nonzero(valid_mask)
            )

            valid_pixels += count_valid

            invalid_pixels += (
                raw.size - count_valid
            )

            if count_valid == 0:
                continue

            # ==================================================
            # 3. TRICH XUAT VI TRI PIXEL
            # ==================================================

            local_rows, cols = np.where(valid_mask)

            global_rows = (
                local_rows + row_start
            )

            # Toa do tam pixel theo Affine Transform
            xs, ys = rasterio.transform.xy(
                src.transform,
                global_rows,
                cols,
                offset="center"
            )

            xs = np.asarray(xs, dtype=np.float64)
            ys = np.asarray(ys, dtype=np.float64)

            # ==================================================
            # 4. TRICH XUAT GIA TRI DO SAU
            # ==================================================

            flood_depth = raw[
                local_rows, cols
            ].astype(np.float32)

            # ==================================================
            # 5. TAO NHAN MUC DO NGAP
            # ==================================================

            flood_label = np.select(
                [
                    flood_depth <= THRESHOLD_NO_FLOOD,
                    (
                        (flood_depth > THRESHOLD_NO_FLOOD)
                        & (
                            flood_depth
                            <= THRESHOLD_HEAVY_FLOOD
                        )
                    ),
                    flood_depth > THRESHOLD_HEAVY_FLOOD,
                ],
                [0, 1, 2],
            ).astype(np.uint8)

            # ==================================================
            # 6. TAO BANG DU LIEU
            # ==================================================

            df = pd.DataFrame({
                "x_3857": xs,
                "y_3857": ys,
                "return_period_years": return_period,
                "flood_depth": flood_depth,
                "flood_label": flood_label,
            })

            # ==================================================
            # 7. GHI CSV THEO TUNG KHOI
            # ==================================================

            df.to_csv(
                output_path,
                mode="w" if first_write else "a",
                header=first_write,
                index=False,
                encoding="utf-8",
            )

            first_write = False

            counts = df[
                "flood_label"
            ].value_counts()

            for label in [0, 1, 2]:
                label_counts[label] += int(
                    counts.get(label, 0)
                )

    # ========================================================
    # 8. THONG KE TUNG KICH BAN
    # ========================================================

    statistics.append({
        "scenario": filename,
        "return_period_years": return_period,
        "total_pixels": total_pixels,
        "valid_pixels": valid_pixels,
        "invalid_pixels": invalid_pixels,
        "label_0_count": label_counts[0],
        "label_1_count": label_counts[1],
        "label_2_count": label_counts[2],
        "label_0_percent": (
            label_counts[0] / valid_pixels * 100
            if valid_pixels else 0
        ),
        "label_1_percent": (
            label_counts[1] / valid_pixels * 100
            if valid_pixels else 0
        ),
        "label_2_percent": (
            label_counts[2] / valid_pixels * 100
            if valid_pixels else 0
        ),
    })

    print(f"  Tong pixel    : {total_pixels:,}")
    print(f"  Pixel hop le  : {valid_pixels:,}")
    print(f"  Pixel loai bo : {invalid_pixels:,}")
    print(f"  Nhan 0        : {label_counts[0]:,}")
    print(f"  Nhan 1        : {label_counts[1]:,}")
    print(f"  Nhan 2        : {label_counts[2]:,}")
    print(f"  Da luu        : {output_path}")

# ============================================================
# 9. XUAT BAO CAO TONG HOP
# ============================================================

summary = pd.DataFrame(statistics)

summary_path = (
    OUTPUT_DIR / "ml_preprocessing_summary.csv"
)

summary.to_csv(
    summary_path,
    index=False,
    encoding="utf-8-sig"
)

# ============================================================
# 10. KIEM TRA TINH NHAT QUAN
# ============================================================

for _, row in summary.iterrows():

    label_total = (
        row["label_0_count"]
        + row["label_1_count"]
        + row["label_2_count"]
    )

    if label_total != row["valid_pixels"]:
        raise RuntimeError(
            f"Sai so luong nhan: {row['scenario']}"
        )

    if (
        row["valid_pixels"] + row["invalid_pixels"]
        != row["total_pixels"]
    ):
        raise RuntimeError(
            f"Sai so luong pixel: {row['scenario']}"
        )

print("\n" + "=" * 65)
print("HOAN THANH TIEN XU LY DU LIEU HOC MAY")
print("=" * 65)

print(
    summary[
        [
            "return_period_years",
            "valid_pixels",
            "label_0_count",
            "label_1_count",
            "label_2_count",
        ]
    ].to_string(index=False)
)

print("\nBao cao:", summary_path)
print("Thu muc ket qua:", OUTPUT_DIR)

print("\nKHONG THAY DOI DU LIEU GOC HOAC MO HINH HIEN TAI.")
