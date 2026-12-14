
from pathlib import Path
import hashlib

import numpy as np
import pandas as pd
import rasterio

# ============================================================
# 1. CAU HINH
# ============================================================

from config.paths import ROOT

INPUT_DIR = ROOT / "results_tiff" / "ml_preprocessing"
RASTER_DIR = ROOT / "data" / "raw"
OUTPUT_DIR = ROOT / "results_tiff" / "ml_split"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

SCENARIOS = [2, 5, 10, 20, 50, 100]

CHUNK_SIZE = 100_000

# Kich thuoc khoi khong gian theo pixel raster
BLOCK_SIZE_PIXELS = 128

TRAIN_RATIO = 0.70
VAL_RATIO = 0.15

SEED = 42

FEATURE_COLUMNS = [
    "x_3857",
    "y_3857",
    "return_period_years",
]

TARGET_COLUMN = "flood_label"

DATA_COLUMNS = FEATURE_COLUMNS + [
    "flood_depth",
    TARGET_COLUMN,
]

SPLITS = ["train", "validation", "test"]

# ============================================================
# 2. HAM GAN TAP DU LIEU CHO MOI KHOI
# ============================================================

def assign_split(block_x, block_y):
    """
    Gan moi khoi khong gian vao mot tap duy nhat.
    Cung block_x, block_y luon nhan cung ket qua.
    """

    key = f"{SEED}:{block_x}:{block_y}"

    digest = hashlib.blake2b(
        key.encode("utf-8"),
        digest_size=8
    ).digest()

    value = int.from_bytes(
        digest, byteorder="big"
    ) / (2 ** 64)

    if value < TRAIN_RATIO:
        return "train"

    if value < TRAIN_RATIO + VAL_RATIO:
        return "validation"

    return "test"


# ============================================================
# 3. DOC THONG TIN LUOI RASTER CHUAN
# ============================================================

reference_path = RASTER_DIR / "2years.tif"

with rasterio.open(reference_path) as src:

    if src.crs is None or src.crs.to_epsg() != 3857:
        raise ValueError(
            "Raster chuan khong phai EPSG:3857"
        )

    transform = src.transform

    raster_width = src.width
    raster_height = src.height

    # Lay ma tran nghich dao Affine Transform
    inverse_transform = ~transform

print("=" * 70)
print("CHIA DU LIEU ML THEO KHOI KHONG GIAN - FLOODCANTHO")
print("=" * 70)

print("Raster:", raster_width, "x", raster_height)
print("Block size:", BLOCK_SIZE_PIXELS, "pixels")
print("Seed:", SEED)

# ============================================================
# 4. KIEM TRA FILE DAU VAO
# ============================================================

for period in SCENARIOS:

    csv_path = INPUT_DIR / f"ml_{period}years.csv"

    if not csv_path.exists():
        raise FileNotFoundError(
            f"Khong tim thay: {csv_path}"
        )

# ============================================================
# 5. CHUAN BI THONG KE
# ============================================================

stats = {
    split: {
        "rows": 0,
        "label_0": 0,
        "label_1": 0,
        "label_2": 0,
    }
    for split in SPLITS
}

# Luu block de kiem tra trung lap
block_sets = {
    split: set()
    for split in SPLITS
}

# Xoa cac file output cu de tranh cong don nhieu lan
for split in SPLITS:

    output_path = OUTPUT_DIR / f"{split}.csv"

    if output_path.exists():
        output_path.unlink()

# ============================================================
# 6. XU LY TUNG FILE CSV
# ============================================================

for period in SCENARIOS:

    csv_path = INPUT_DIR / f"ml_{period}years.csv"

    print(f"\nDang xu ly kich ban {period} nam")

    processed = 0

    reader = pd.read_csv(
        csv_path,
        chunksize=CHUNK_SIZE,
        dtype={
            "x_3857": "float64",
            "y_3857": "float64",
            "return_period_years": "int16",
            "flood_depth": "float32",
            "flood_label": "int8",
        }
    )

    for chunk in reader:

        # ====================================================
        # 7. CHUYEN TOA DO VE CHI SO PIXEL
        # ====================================================

        xs = chunk["x_3857"].to_numpy()
        ys = chunk["y_3857"].to_numpy()

        # Affine inverse: x/y -> col/row
        cols_float, rows_float = (
            inverse_transform * (xs, ys)
        )

        cols = np.floor(cols_float).astype(np.int64)
        rows = np.floor(rows_float).astype(np.int64)

        if (
            np.any(cols < 0)
            or np.any(cols >= raster_width)
            or np.any(rows < 0)
            or np.any(rows >= raster_height)
        ):
            raise ValueError(
                "Phat hien toa do ngoai pham vi raster"
            )

        # ====================================================
        # 8. XAC DINH KHOI KHONG GIAN
        # ====================================================

        block_x = cols // BLOCK_SIZE_PIXELS
        block_y = rows // BLOCK_SIZE_PIXELS

        chunk["block_x"] = block_x
        chunk["block_y"] = block_y

        # Chi tinh hash cho cac block duy nhat
        unique_blocks = chunk[
            ["block_x", "block_y"]
        ].drop_duplicates()

        block_mapping = {}

        for bx, by in unique_blocks.itertuples(
            index=False, name=None
        ):

            block_mapping[(bx, by)] = assign_split(
                bx, by
            )

        chunk["split"] = [
            block_mapping[(bx, by)]
            for bx, by in zip(block_x, block_y)
        ]

        # ====================================================
        # 9. GHI DU LIEU VAO 3 TAP
        # ====================================================

        for split in SPLITS:

            subset = chunk[
                chunk["split"] == split
            ]

            if subset.empty:
                continue

            output_path = (
                OUTPUT_DIR / f"{split}.csv"
            )

            # Giu 5 cot ML va 2 cot block de kiem tra
            output_columns = DATA_COLUMNS + [
                "block_x",
                "block_y",
            ]

            subset[output_columns].to_csv(
                output_path,
                mode="a",
                header=not output_path.exists(),
                index=False,
            )

            stats[split]["rows"] += len(subset)

            label_counts = subset[
                "flood_label"
            ].value_counts()

            for label in [0, 1, 2]:

                stats[split][
                    f"label_{label}"
                ] += int(
                    label_counts.get(label, 0)
                )

            blocks = subset[
                ["block_x", "block_y"]
            ].drop_duplicates()

            block_sets[split].update(
                blocks.itertuples(
                    index=False,
                    name=None
                )
            )

        processed += len(chunk)

    print(
        f"  Da xu ly: {processed:,} ban ghi"
    )

# ============================================================
# 10. KIEM TRA KHONG TRUNG KHOI
# ============================================================

train_blocks = block_sets["train"]
val_blocks = block_sets["validation"]
test_blocks = block_sets["test"]

assert train_blocks.isdisjoint(val_blocks)
assert train_blocks.isdisjoint(test_blocks)
assert val_blocks.isdisjoint(test_blocks)

print("\nKiem tra trung khoi: PASS")

# ============================================================
# 11. XUAT BAO CAO
# ============================================================

total_rows = sum(
    stats[split]["rows"]
    for split in SPLITS
)

summary_rows = []

for split in SPLITS:

    row = stats[split]

    summary_rows.append({
        "split": split,
        "rows": row["rows"],
        "percentage": (
            row["rows"] / total_rows * 100
            if total_rows else 0
        ),
        "unique_blocks": len(block_sets[split]),
        "label_0": row["label_0"],
        "label_1": row["label_1"],
        "label_2": row["label_2"],
        "label_0_percent": (
            row["label_0"] / row["rows"] * 100
            if row["rows"] else 0
        ),
        "label_1_percent": (
            row["label_1"] / row["rows"] * 100
            if row["rows"] else 0
        ),
        "label_2_percent": (
            row["label_2"] / row["rows"] * 100
            if row["rows"] else 0
        ),
    })

summary = pd.DataFrame(summary_rows)

summary_path = OUTPUT_DIR / "split_summary.csv"

summary.to_csv(
    summary_path,
    index=False,
    encoding="utf-8-sig"
)

print("\n" + "=" * 70)
print("HOAN THANH CHIA DU LIEU")
print("=" * 70)

print(
    summary[
        [
            "split",
            "rows",
            "percentage",
            "unique_blocks",
            "label_0",
            "label_1",
            "label_2",
        ]
    ].to_string(index=False)
)

print("\nTong ban ghi:", f"{total_rows:,}")
print("Bao cao:", summary_path)
print("Thu muc:", OUTPUT_DIR)

print("\nKHONG THAY DOI DU LIEU HOAC MO HINH HIEN TAI.")
