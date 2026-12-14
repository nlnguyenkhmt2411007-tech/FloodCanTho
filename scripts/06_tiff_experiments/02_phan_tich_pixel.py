
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

# ============================================================
# 1. CAU HINH
# ============================================================

from config.paths import ROOT
DATA_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "results_tiff"

OUT_DIR.mkdir(parents=True, exist_ok=True)

SCENARIOS = {
    "2years.tif": "2 nam",
    "5years.tif": "5 nam",
    "10years.tif": "10 nam",
    "20years.tif": "20 nam",
    "50years.tif": "50 nam",
    "100years.tif": "100 nam",
    "2011inundationMap.tif": "Nam 2011",
}

RAIN_FILES = list(SCENARIOS.keys())[:6]

THRESHOLDS = [0.1, 0.3, 0.5, 1.0]

BINS = [-np.inf, 0.1, 0.3, 0.5, 1.0, 2.0, np.inf]

LABELS = [
    "<= 0.1",
    "0.1 - 0.3",
    "0.3 - 0.5",
    "0.5 - 1.0",
    "1.0 - 2.0",
    "> 2.0",
]

rng = np.random.default_rng(42)

summary_rows = []
class_rows = []
threshold_rows = []

# ============================================================
# 2. DOC TIFF VA KHAM PHA PIXEL
# ============================================================

for filename, scenario in SCENARIOS.items():

    path = DATA_DIR / filename

    if not path.exists():
        print(f"Khong tim thay: {path}")
        continue

    print(f"\nDang phan tich: {filename}")

    with rasterio.open(path) as src:

        raster = src.read(1, masked=True)

        valid_mask = (
            ~np.ma.getmaskarray(raster)
            & np.isfinite(raster.data)
        )

        values = raster.data[valid_mask].astype(np.float64)

        if len(values) == 0:
            print("Khong co pixel hop le.")
            continue

        positive_values = values[values > 0]

        summary_rows.append({
            "scenario": scenario,
            "filename": filename,
            "width": src.width,
            "height": src.height,
            "resolution_x": src.res[0],
            "resolution_y": src.res[1],
            "crs": str(src.crs),
            "valid_pixels": len(values),
            "min_value": float(values.min()),
            "max_value": float(values.max()),
            "mean_value": float(values.mean()),
            "median_value": float(np.median(values)),
            "std_value": float(values.std()),
            "positive_pixels": len(positive_values),
            "positive_mean": (
                float(positive_values.mean())
                if len(positive_values) else 0
            ),
        })

        # Phan tich theo nguong
        for threshold in THRESHOLDS:

            count = int(np.count_nonzero(values > threshold))

            threshold_rows.append({
                "scenario": scenario,
                "filename": filename,
                "threshold": threshold,
                "pixel_count": count,
                "percentage": count / len(values) * 100,
            })

        # Phan cap gia tri pixel
        categories = pd.cut(
            values,
            bins=BINS,
            labels=LABELS,
            include_lowest=True
        )

        counts = pd.Series(categories).value_counts()

        for label in LABELS:

            count = int(counts.get(label, 0))

            class_rows.append({
                "scenario": scenario,
                "filename": filename,
                "value_range": label,
                "pixel_count": count,
                "percentage": count / len(values) * 100,
            })

        # Lay mau 10,000 pixel de xuat bang
        coordinates = np.argwhere(valid_mask)

        sample_size = min(10000, len(coordinates))

        indices = rng.choice(
            len(coordinates),
            size=sample_size,
            replace=False
        )

        sample_coords = coordinates[indices]

        rows = sample_coords[:, 0]
        cols = sample_coords[:, 1]

        xs, ys = rasterio.transform.xy(
            src.transform,
            rows,
            cols,
            offset="center"
        )

        pixel_table = pd.DataFrame({
            "scenario": scenario,
            "row": rows,
            "column": cols,
            "x_epsg3857": xs,
            "y_epsg3857": ys,
            "pixel_value": raster.data[rows, cols],
        })

        pixel_table.to_csv(
            OUT_DIR / f"pixel_sample_{filename}.csv",
            index=False,
            encoding="utf-8-sig"
        )

# ============================================================
# 3. XUAT BANG CSV
# ============================================================

summary = pd.DataFrame(summary_rows)
classes = pd.DataFrame(class_rows)
thresholds = pd.DataFrame(threshold_rows)

if summary.empty:
    raise RuntimeError("Khong co du lieu TIFF de phan tich.")

summary.to_csv(
    OUT_DIR / "01_raster_summary.csv",
    index=False,
    encoding="utf-8-sig"
)

classes.to_csv(
    OUT_DIR / "02_pixel_classes.csv",
    index=False,
    encoding="utf-8-sig"
)

thresholds.to_csv(
    OUT_DIR / "03_threshold_statistics.csv",
    index=False,
    encoding="utf-8-sig"
)

# ============================================================
# 4. CHUAN BI DU LIEU VE BIEU DO
# ============================================================

rain_summary = summary.set_index("filename").loc[
    [f for f in RAIN_FILES if f in summary["filename"].values]
].reset_index()

rain_thresholds = thresholds[
    thresholds["filename"].isin(RAIN_FILES)
].copy()

rain_classes = classes[
    classes["filename"].isin(RAIN_FILES)
].copy()

plt.rcParams.update({
    "font.size": 11,
    "axes.titlesize": 14,
    "axes.labelsize": 11,
    "figure.dpi": 120,
})

def save_chart(filename):
    plt.tight_layout()
    plt.savefig(
        OUT_DIR / filename,
        dpi=200,
        bbox_inches="tight"
    )
    plt.close()

# ============================================================
# 5. BIEU DO 1 - PIXEL VUOT NGUONG 0.1
# ============================================================

data_01 = rain_thresholds[
    rain_thresholds["threshold"] == 0.1
].set_index("filename").reindex(RAIN_FILES)

fig, ax = plt.subplots(figsize=(11, 6))

bars = ax.bar(
    [SCENARIOS[f] for f in RAIN_FILES],
    data_01["pixel_count"],
    color="#2385B9"
)

ax.set_title("Pixels exceeding threshold 0.1")
ax.set_xlabel("Rainfall return period")
ax.set_ylabel("Number of pixels")
ax.grid(axis="y", alpha=0.2)

for bar in bars:
    ax.annotate(
        f"{bar.get_height():,.0f}",
        (
            bar.get_x() + bar.get_width() / 2,
            bar.get_height()
        ),
        ha="center",
        va="bottom",
        fontsize=9
    )

save_chart("01_pixels_above_0_1.png")

# ============================================================
# 6. BIEU DO 2 - TY LE PIXEL THEO NGUONG
# ============================================================

pivot_threshold = rain_thresholds.pivot(
    index="filename",
    columns="threshold",
    values="percentage"
).reindex(RAIN_FILES)

ax = pivot_threshold.plot(
    kind="bar",
    figsize=(12, 6),
    width=0.8
)

ax.set_xticklabels(
    [SCENARIOS[f] for f in RAIN_FILES],
    rotation=0
)

ax.set_title("Percentage of pixels above thresholds")
ax.set_xlabel("Rainfall return period")
ax.set_ylabel("Percentage of valid pixels (%)")
ax.legend(title="Threshold")
ax.grid(axis="y", alpha=0.2)

save_chart("02_threshold_comparison.png")

# ============================================================
# 7. BIEU DO 3 - GIA TRI PIXEL TRUNG BINH
# ============================================================

fig, ax = plt.subplots(figsize=(11, 6))

bars = ax.bar(
    rain_summary["scenario"],
    rain_summary["mean_value"],
    color="#37A89C"
)

ax.set_title("Mean TIFF pixel value")
ax.set_xlabel("Rainfall return period")
ax.set_ylabel("Mean pixel value")
ax.grid(axis="y", alpha=0.2)

for bar in bars:
    ax.annotate(
        f"{bar.get_height():.4f}",
        (
            bar.get_x() + bar.get_width() / 2,
            bar.get_height()
        ),
        ha="center",
        va="bottom",
        fontsize=9
    )

save_chart("03_mean_pixel_value.png")

# ============================================================
# 8. BIEU DO 4 - GIA TRI PIXEL LON NHAT
# ============================================================

fig, ax = plt.subplots(figsize=(11, 6))

bars = ax.bar(
    rain_summary["scenario"],
    rain_summary["max_value"],
    color="#E58B46"
)

ax.set_title("Maximum TIFF pixel value")
ax.set_xlabel("Rainfall return period")
ax.set_ylabel("Maximum pixel value")
ax.grid(axis="y", alpha=0.2)

for bar in bars:
    ax.annotate(
        f"{bar.get_height():.3f}",
        (
            bar.get_x() + bar.get_width() / 2,
            bar.get_height()
        ),
        ha="center",
        va="bottom",
        fontsize=9
    )

save_chart("04_max_pixel_value.png")

# ============================================================
# 9. BIEU DO 5 - PHAN BO PIXEL THEO CAP
# ============================================================

pivot_classes = rain_classes.pivot(
    index="filename",
    columns="value_range",
    values="pixel_count"
).reindex(index=RAIN_FILES, columns=LABELS).fillna(0)

ax = pivot_classes.plot(
    kind="bar",
    stacked=True,
    figsize=(13, 7),
    width=0.8
)

ax.set_xticklabels(
    [SCENARIOS[f] for f in RAIN_FILES],
    rotation=0
)

ax.set_title("Pixel distribution by value range")
ax.set_xlabel("Rainfall return period")
ax.set_ylabel("Number of valid pixels")
ax.legend(
    title="Pixel value range",
    bbox_to_anchor=(1.02, 1),
    loc="upper left"
)
ax.grid(axis="y", alpha=0.2)

save_chart("05_pixel_class_distribution.png")

# ============================================================
# 10. HOAN THANH
# ============================================================

print("\n" + "=" * 60)
print("HOAN THANH PHAN TICH TIFF - FLOODCANTHO")
print("=" * 60)

print("\nBANG TONG HOP:")
print(summary[
    [
        "scenario",
        "valid_pixels",
        "mean_value",
        "max_value"
    ]
].to_string(index=False))

print("\nDa xuat:")
print("- 01_raster_summary.csv")
print("- 02_pixel_classes.csv")
print("- 03_threshold_statistics.csv")
print("- 7 bang mau pixel CSV")
print("- 5 bieu do PNG")

print(f"\nThu muc ket qua: {OUT_DIR}")
