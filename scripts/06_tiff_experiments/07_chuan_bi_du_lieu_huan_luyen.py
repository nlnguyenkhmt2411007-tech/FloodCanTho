
from pathlib import Path
import numpy as np
import pandas as pd

# ============================================================
# 1. CAU HINH
# ============================================================

from config.paths import ROOT

INPUT_DIR = ROOT / "results_tiff" / "ml_split"
OUTPUT_DIR = ROOT / "results_tiff" / "ml_training_ready"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

SEED = 42
CHUNK_SIZE = 100_000

SAMPLE_SIZES = {
    "train": 300_000,
    "validation": 100_000,
    "test": 100_000,
}

# Ty le lay mau Train mong muon
# Chi ap dung cho tap huan luyen
TRAIN_CLASS_RATIOS = {
    0: 0.50,
    1: 0.30,
    2: 0.20,
}

COLUMNS = [
    "x_3857",
    "y_3857",
    "return_period_years",
    "flood_depth",
    "flood_label",
    "block_x",
    "block_y",
]

DTYPES = {
    "x_3857": "float64",
    "y_3857": "float64",
    "return_period_years": "int16",
    "flood_depth": "float32",
    "flood_label": "int8",
    "block_x": "int32",
    "block_y": "int32",
}

# ============================================================
# 2. HAM LAY MAU RESERVOIR
# ============================================================

def reservoir_sample(csv_path, target_size, label=None, seed=42):
    """
    Lay mau ngau nhien khong hoan lai tu CSV lon.

    Neu label=None: lay mau tu toan bo tap.
    Neu label=0/1/2: chi lay mau tu nhan tuong ung.

    Moi dong phu hop co xac suat duoc chon nhu nhau.
    """

    rng = np.random.default_rng(seed)

    reservoir = None
    seen = 0

    for chunk in pd.read_csv(
        csv_path,
        chunksize=CHUNK_SIZE,
        usecols=COLUMNS,
        dtype=DTYPES,
    ):

        if label is not None:
            chunk = chunk[
                chunk["flood_label"] == label
            ]

        if chunk.empty:
            continue

        values = chunk.to_numpy()

        for row in values:

            seen += 1

            if reservoir is None:
                reservoir = np.empty(
                    (target_size, len(COLUMNS)),
                    dtype=np.float64
                )

            if seen <= target_size:
                reservoir[seen - 1] = row

            else:
                index = rng.integers(0, seen)

                if index < target_size:
                    reservoir[index] = row

    if reservoir is None:
        raise RuntimeError(
            f"Khong co du lieu phu hop: {csv_path}"
        )

    actual_size = min(seen, target_size)

    if actual_size < target_size:
        raise RuntimeError(
            f"Khong du mau: yeu cau {target_size}, "
            f"chi co {actual_size}"
        )

    df = pd.DataFrame(
        reservoir[:actual_size],
        columns=COLUMNS
    )

    # Khoi phuc kieu du lieu
    for col, dtype in DTYPES.items():
        df[col] = df[col].astype(dtype)

    return df


# ============================================================
# 3. LAY MAU TRAIN THEO NHAN
# ============================================================

print("=" * 65)
print("CHUAN BI DU LIEU HUAN LUYEN - FLOODCANTHO")
print("=" * 65)

train_path = INPUT_DIR / "train.csv"

if not train_path.exists():
    raise FileNotFoundError(train_path)

train_parts = []

for label, ratio in TRAIN_CLASS_RATIOS.items():

    target = round(
        SAMPLE_SIZES["train"] * ratio
    )

    print(
        f"\nDang lay mau Train - nhan {label}: "
        f"{target:,} dong"
    )

    part = reservoir_sample(
        train_path,
        target_size=target,
        label=label,
        seed=SEED + label,
    )

    train_parts.append(part)

train_sample = pd.concat(
    train_parts,
    ignore_index=True
)

train_sample = train_sample.sample(
    frac=1,
    random_state=SEED
).reset_index(drop=True)

train_output = OUTPUT_DIR / "train_sample.csv"

train_sample.to_csv(
    train_output,
    index=False,
    encoding="utf-8"
)

print(
    "\nDa luu Train:",
    f"{len(train_sample):,}",
    "dong"
)

# ============================================================
# 4. LAY MAU VALIDATION VA TEST
# ============================================================

samples = {
    "train": train_sample
}

for split in ["validation", "test"]:

    csv_path = INPUT_DIR / f"{split}.csv"

    if not csv_path.exists():
        raise FileNotFoundError(csv_path)

    print(
        f"\nDang lay mau {split}: "
        f"{SAMPLE_SIZES[split]:,} dong"
    )

    df = reservoir_sample(
        csv_path,
        target_size=SAMPLE_SIZES[split],
        label=None,
        seed=SEED + (
            100 if split == "validation" else 200
        ),
    )

    output_path = (
        OUTPUT_DIR / f"{split}_sample.csv"
    )

    df.to_csv(
        output_path,
        index=False,
        encoding="utf-8"
    )

    samples[split] = df

    print(
        f"Da luu {split}: {len(df):,} dong"
    )

# ============================================================
# 5. KIEM TRA KHONG TRUNG KHOI
# ============================================================

block_sets = {}

for split, df in samples.items():

    block_sets[split] = set(
        zip(df["block_x"], df["block_y"])
    )

assert block_sets["train"].isdisjoint(
    block_sets["validation"]
)

assert block_sets["train"].isdisjoint(
    block_sets["test"]
)

assert block_sets["validation"].isdisjoint(
    block_sets["test"]
)

print("\nKiem tra trung khoi: PASS")

# ============================================================
# 6. THONG KE PHAN BO NHAN
# ============================================================

summary_rows = []

for split, df in samples.items():

    counts = df["flood_label"].value_counts()

    total = len(df)

    summary_rows.append({
        "split": split,
        "total_rows": total,
        "label_0": int(counts.get(0, 0)),
        "label_1": int(counts.get(1, 0)),
        "label_2": int(counts.get(2, 0)),
        "label_0_percent": (
            counts.get(0, 0) / total * 100
        ),
        "label_1_percent": (
            counts.get(1, 0) / total * 100
        ),
        "label_2_percent": (
            counts.get(2, 0) / total * 100
        ),
        "unique_blocks": len(block_sets[split]),
    })

summary = pd.DataFrame(summary_rows)

summary_path = (
    OUTPUT_DIR / "training_sample_summary.csv"
)

summary.to_csv(
    summary_path,
    index=False,
    encoding="utf-8-sig"
)

# ============================================================
# 7. KET QUA
# ============================================================

print("\n" + "=" * 65)
print("HOAN THANH CHUAN BI DU LIEU HUAN LUYEN")
print("=" * 65)

print(
    summary[
        [
            "split",
            "total_rows",
            "label_0",
            "label_1",
            "label_2",
            "unique_blocks",
        ]
    ].to_string(index=False)
)

print("\nBao cao:", summary_path)
print("Thu muc:", OUTPUT_DIR)

print(
    "\nKHONG THAY DOI CSV GOC HOAC MO HINH HIEN TAI."
)
