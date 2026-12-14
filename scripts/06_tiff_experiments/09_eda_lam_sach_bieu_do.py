
from pathlib import Path
import csv
import numpy as np
import rasterio

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# =========================================================
# 1. CAU HINH
# =========================================================

from config.paths import ROOT
INPUT_DIR = ROOT / "data" / "raw"
OUTPUT_DIR = ROOT / "results_tiff" / "eda_cleaning_visual"
CLEAN_DIR = OUTPUT_DIR / "cleaned"
CHART_DIR = OUTPUT_DIR / "charts"

CLEAN_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

FILES = [
    "2years.tif",
    "5years.tif",
    "10years.tif",
    "20years.tif",
    "50years.tif",
    "100years.tif",
    "2011inundationMap.tif",
]

NODATA_OUTPUT = -9999.0

# =========================================================
# 2. KHAM PHA VA LAM SACH
# =========================================================

def process_raster(filename):
    input_path = INPUT_DIR / filename
    output_path = CLEAN_DIR / filename

    if not input_path.exists():
        raise FileNotFoundError(input_path)

    print(f"\nDang xu ly: {filename}")

    with rasterio.open(input_path) as src:
        profile = src.profile.copy()

        profile.pop("blockxsize", None)
        profile.pop("blockysize", None)

        profile.update(
            driver="GTiff",
            dtype="float32",
            nodata=NODATA_OUTPUT,
            tiled=True,
            blockxsize=256,
            blockysize=256,
            compress="deflate",
            predictor=3,
            count=1,
        )

        total = src.width * src.height
        nodata_count = 0
        nan_count = 0
        inf_count = 0
        negative_count = 0
        zero_count = 0
        positive_count = 0
        valid_before = 0
        valid_after = 0

        min_value = float("inf")
        max_value = float("-inf")
        sum_value = 0.0
        sum_squares = 0.0

        with rasterio.open(output_path, "w", **profile) as dst:
            for _, window in src.block_windows(1):
                raw = src.read(1, window=window)
                mask = src.read_masks(1, window=window) == 0

                nodata_count += int(mask.sum())

                # Kiem tra gia tri khong hop le tren vung
                # khong bi raster mask danh dau.
                unmasked = ~mask

                nan_mask = np.isnan(raw) & unmasked
                inf_mask = np.isinf(raw) & unmasked

                nan_count += int(nan_mask.sum())
                inf_count += int(inf_mask.sum())

                valid = (
                    unmasked
                    & np.isfinite(raw)
                    & (raw != NODATA_OUTPUT)
                )

                # Khong tu dong xoa gia tri am:
                # chi ghi nhan de kiem tra khoa hoc.
                values = raw[valid].astype(np.float64)

                negative_count += int((values < 0).sum())
                zero_count += int((values == 0).sum())
                positive_count += int((values > 0).sum())

                count = len(values)
                valid_before += count
                valid_after += count

                if count:
                    min_value = min(min_value, float(values.min()))
                    max_value = max(max_value, float(values.max()))
                    sum_value += float(values.sum())
                    sum_squares += float(np.square(values).sum())

                cleaned = np.full(
                    raw.shape,
                    NODATA_OUTPUT,
                    dtype=np.float32,
                )

                cleaned[valid] = raw[valid]
                dst.write(cleaned, 1, window=window)

    mean = sum_value / valid_after if valid_after else None

    variance = (
        max(0.0, sum_squares / valid_after - mean ** 2)
        if valid_after else None
    )

    std = np.sqrt(variance) if variance is not None else None

    return {
        "file": filename,
        "width": src.width,
        "height": src.height,
        "total_pixels": total,
        "nodata_pixels": nodata_count,
        "nan_pixels": nan_count,
        "inf_pixels": inf_count,
        "negative_pixels": negative_count,
        "zero_pixels": zero_count,
        "positive_pixels": positive_count,
        "valid_before": valid_before,
        "valid_after": valid_after,
        "invalid_after": total - valid_after,
        "valid_percent": round(valid_after / total * 100, 4),
        "min_depth": min_value if valid_after else None,
        "max_depth": max_value if valid_after else None,
        "mean_depth": mean,
        "std_depth": float(std) if std is not None else None,
    }


# =========================================================
# 3. XUAT CSV
# =========================================================

def save_csv(rows):
    path = OUTPUT_DIR / "eda_cleaning_statistics.csv"

    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nDa luu CSV: {path}")


# =========================================================
# 4. VE BIEU DO COT
# =========================================================

def save_chart(filename):
    plt.tight_layout()
    plt.savefig(CHART_DIR / filename, dpi=220, bbox_inches="tight")
    plt.close()
    print(f"Da luu bieu do: {filename}")


def create_charts(rows):
    labels = [r["file"].replace(".tif", "") for r in rows]
    x = np.arange(len(labels))

    # Bieu do 1: Pixel hop le va khong hop le
    plt.figure(figsize=(12, 6))
    plt.bar(
        x - 0.2,
        [r["valid_after"] for r in rows],
        width=0.4,
        label="Valid pixels",
        color="#2474B5",
    )
    plt.bar(
        x + 0.2,
        [r["invalid_after"] for r in rows],
        width=0.4,
        label="Invalid pixels",
        color="#E58A3C",
    )
    plt.xticks(x, labels, rotation=20)
    plt.ylabel("Number of pixels")
    plt.title("Valid and invalid pixels by GeoTIFF")
    plt.legend()
    plt.grid(axis="y", alpha=0.2)
    save_chart("01_valid_invalid_pixels.png")

    # Bieu do 2: Ty le pixel hop le
    plt.figure(figsize=(11, 6))
    bars = plt.bar(
        labels,
        [r["valid_percent"] for r in rows],
        color="#328F83",
    )
    for bar in bars:
        plt.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.5,
            f"{bar.get_height():.2f}%",
            ha="center",
            fontsize=9,
        )
    plt.ylim(0, 105)
    plt.ylabel("Valid pixels (%)")
    plt.title("Percentage of valid pixels")
    plt.xticks(rotation=20)
    save_chart("02_valid_pixel_percentage.png")

    # Bieu do 3: Do sau trung binh
    plt.figure(figsize=(11, 6))
    plt.bar(
        labels,
        [r["mean_depth"] for r in rows],
        color="#5279A8",
    )
    plt.ylabel("Mean raster value")
    plt.title("Mean valid raster value by scenario")
    plt.xticks(rotation=20)
    plt.grid(axis="y", alpha=0.2)
    save_chart("03_mean_raster_value.png")

    # Bieu do 4: So pixel hop le truoc/sau
    plt.figure(figsize=(12, 6))
    plt.bar(
        x - 0.2,
        [r["valid_before"] for r in rows],
        width=0.4,
        label="Before cleaning",
        color="#7A89B8",
    )
    plt.bar(
        x + 0.2,
        [r["valid_after"] for r in rows],
        width=0.4,
        label="After cleaning",
        color="#46A28A",
    )
    plt.xticks(x, labels, rotation=20)
    plt.ylabel("Number of valid pixels")
    plt.title("Valid pixels before and after cleaning")
    plt.legend()
    plt.grid(axis="y", alpha=0.2)
    save_chart("04_before_after_cleaning.png")


# =========================================================
# 5. CHAY CHUONG TRINH
# =========================================================

def main():
    rows = []

    for filename in FILES:
        result = process_raster(filename)
        rows.append(result)

        print(
            f"Valid: {result['valid_after']:,} | "
            f"NoData: {result['nodata_pixels']:,} | "
            f"NaN: {result['nan_pixels']} | "
            f"Inf: {result['inf_pixels']}"
        )

    save_csv(rows)
    create_charts(rows)

    print("\nHOAN THANH EDA + CLEANING + BAR CHARTS")
    print(f"Thu muc ket qua: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
