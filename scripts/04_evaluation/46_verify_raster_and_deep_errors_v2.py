from pathlib import Path
from datetime import datetime
import json
import hashlib

import numpy as np
import pandas as pd
import rasterio

from rasterio.transform import xy
from rasterio.warp import transform
from rasterio.crs import CRS

# ==================================================
# 1. CONFIGURATION
# ==================================================

ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = ROOT / "data" / "raw"

RUN_DIR = (
    ROOT / "reports" / "chapter5"
    / "20261206_215045_359222"
)

INPUT_FILE = RUN_DIR / "test_predictions.csv"
MANIFEST_FILE = RUN_DIR / "evaluation_manifest.json"

TEST_FILE = (
    ROOT / "data" / "processed"
    / "test_dataset_v2.csv"
)

SCENARIOS = [2, 5, 10, 20, 50, 100]
MODELS = ["DT", "RF", "ET"]

DEPTH_THRESHOLD = 0.30
DEEP_THRESHOLD = 1.00
PROB_THRESHOLD = 0.50

DEPTH_TOLERANCE = 1e-6
COORD_TOLERANCE = 1e-4

BLOCK_SIZE = 200

EXPECTED_DEEP = {
    "DT": (2, 51),
    "RF": (2, 51),
    "ET": (12, 41),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    h = hashlib.sha256()

    with path.open("rb") as f:
        for chunk in iter(
            lambda: f.read(1024 * 1024), b""
        ):
            h.update(chunk)

    return h.hexdigest()


# ==================================================
# 2. LOAD VERIFIED PREDICTIONS
# ==================================================

print("CHAPTER 5 - RASTER AND DEEP ERROR AUDIT")

with open(MANIFEST_FILE, encoding="utf-8") as f:
    manifest = json.load(f)

require(
    manifest["all_original_metrics_match"],
    "Original evaluation audit failed",
)

require(
    sha256(TEST_FILE) == manifest["test_sha256"],
    "Testing CSV hash mismatch",
)

input_hash = sha256(INPUT_FILE)

df = pd.read_csv(
    INPUT_FILE,
    float_precision="round_trip",
)

original = pd.read_csv(
    TEST_FILE,
    float_precision="round_trip",
)

require(len(df) == 60000, "Invalid sample count")
require(len(original) == len(df), "Testing size mismatch")

fields = [
    "row",
    "col",
    "x_3857",
    "y_3857",
    "return_period_years",
    "depth_m",
]

require(
    np.array_equal(
        df[fields].to_numpy(),
        original[fields].to_numpy(),
    ),
    "Predictions differ from original Testing CSV",
)

require(
    not df.duplicated(
        ["row", "col", "return_period_years"]
    ).any(),
    "Duplicate pixel/scenario records",
)

require(
    np.isfinite(df[fields].to_numpy()).all(),
    "Invalid input values",
)

require(
    (df[["row", "col"]] % 1 == 0).all().all(),
    "Non-integer pixel indices",
)

require(
    set(df["return_period_years"]) == set(SCENARIOS),
    "Unexpected scenarios",
)

require(
    np.array_equal(
        df["reference_label"].to_numpy(),
        (df["depth_m"] >= DEPTH_THRESHOLD)
        .astype(int).to_numpy(),
    ),
    "Invalid reference labels",
)

print("INPUT CSV: VERIFIED")

# ==================================================
# 3. VERIFY AGAINST ORIGINAL GEOTIFF
# ==================================================

audit_rows = []
reference_crs = CRS.from_epsg(3857)

for scenario in SCENARIOS:

    raster_path = RAW_DIR / f"{scenario}years.tif"

    subset = df[
        df["return_period_years"] == scenario
    ]

    require(
        len(subset) == 10000,
        f"Invalid sample count: {scenario}",
    )

    rows = subset["row"].to_numpy(dtype=int)
    cols = subset["col"].to_numpy(dtype=int)

    with rasterio.open(raster_path) as src:

        require(
            src.crs is not None,
            "Raster CRS missing",
        )

        require(
            (
                (rows >= 0)
                & (rows < src.height)
                & (cols >= 0)
                & (cols < src.width)
            ).all(),
            "Pixel index outside raster",
        )

        band = src.read(1, masked=True)

        sampled = band[rows, cols]

        nodata_count = int(
            np.ma.getmaskarray(sampled).sum()
        )

        require(
            nodata_count == 0,
            f"NoData detected: {scenario}",
        )

        raster_depth = np.asarray(
            sampled, dtype=np.float64
        )

        require(
            np.isfinite(raster_depth).all(),
            "Non-finite raster depth",
        )

        require(
            (raster_depth >= 0).all(),
            "Negative raster depth",
        )

        xs, ys = xy(
            src.transform,
            rows,
            cols,
            offset="center",
        )

        if src.crs != reference_crs:

            xs, ys = transform(
                src.crs,
                reference_crs,
                xs,
                ys,
            )

        xs = np.asarray(xs)
        ys = np.asarray(ys)

        depth_error = np.abs(
            raster_depth
            - subset["depth_m"].to_numpy()
        )

        coordinate_error = np.hypot(
            xs - subset["x_3857"].to_numpy(),
            ys - subset["y_3857"].to_numpy(),
        )

        raster_label = (
            raster_depth >= DEPTH_THRESHOLD
        ).astype(int)

        depth_mismatches = int(
            (depth_error > DEPTH_TOLERANCE).sum()
        )

        coordinate_mismatches = int(
            (coordinate_error > COORD_TOLERANCE).sum()
        )

        label_mismatches = int(
            (
                raster_label
                != subset["reference_label"].to_numpy()
            ).sum()
        )

        audit_rows.append({
            "return_period_years": scenario,
            "raster": raster_path.name,
            "raster_crs": str(src.crs),
            "samples": len(subset),
            "nodata_count": nodata_count,
            "depth_mismatches": depth_mismatches,
            "coordinate_mismatches": coordinate_mismatches,
            "label_mismatches": label_mismatches,
            "max_depth_error_m": float(
                depth_error.max()
            ),
            "max_coordinate_error_m": float(
                coordinate_error.max()
            ),
        })

        print(
            f"{scenario:3d} years | "
            f"samples={len(subset)} | "
            f"depth_errors={depth_mismatches} | "
            f"coordinate_errors={coordinate_mismatches} | "
            f"label_errors={label_mismatches} | "
            f"max_depth_error={depth_error.max():.10e}"
        )

audit_df = pd.DataFrame(audit_rows)

error_fields = [
    "nodata_count",
    "depth_mismatches",
    "coordinate_mismatches",
    "label_mismatches",
]

raster_pass = bool(
    audit_df[error_fields].sum().sum() == 0
)

# ==================================================
# 4. OUTPUT DIRECTORY
# ==================================================

OUT = RUN_DIR / (
    "raster_deep_audit_"
    + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
)

OUT.mkdir(parents=True, exist_ok=False)

audit_df.to_csv(
    OUT / "raster_verification.csv",
    index=False,
    encoding="utf-8-sig",
)

require(
    raster_pass,
    f"Raster audit failed. See {OUT}",
)

print("RASTER VERIFICATION: PASS")

# ==================================================
# 5. DEEP FLOOD ERROR ANALYSIS
# ==================================================

deep = df[
    df["depth_m"] >= DEEP_THRESHOLD
].copy()

require(len(deep) == 53, "Unexpected deep record count")

deep["block_row"] = deep["row"] // BLOCK_SIZE
deep["block_col"] = deep["col"] // BLOCK_SIZE

deep.to_csv(
    OUT / "deep_flood_predictions.csv",
    index=False,
    encoding="utf-8-sig",
)

summary_rows = []
location_frames = []
probability_rows = []

for model_id in MODELS:

    probability = f"{model_id}_probability"
    prediction = f"{model_id}_prediction"

    require(
        np.array_equal(
            df[prediction].to_numpy(),
            (df[probability] >= PROB_THRESHOLD)
            .astype(int).to_numpy(),
        ),
        f"Prediction mismatch: {model_id}",
    )

    missed = deep[
        deep[prediction] == 0
    ].copy()

    detected = deep[
        deep[prediction] == 1
    ]

    tp = len(detected)
    fn = len(missed)

    require(
        (tp, fn) == EXPECTED_DEEP[model_id],
        f"Deep counts mismatch: {model_id}",
    )

    locations = (
        missed.groupby(
            ["row", "col", "block_row", "block_col"],
            as_index=False,
        )
        .agg(
            x_3857=("x_3857", "first"),
            y_3857=("y_3857", "first"),
            missed_scenarios=(
                "return_period_years", "count"
            ),
            max_depth_m=("depth_m", "max"),
            mean_probability=(probability, "mean"),
            max_probability=(probability, "max"),
        )
    )

    locations["model_id"] = model_id
    location_frames.append(locations)

    missed_blocks = len(
        missed[["block_row", "block_col"]]
        .drop_duplicates()
    )

    summary_rows.append({
        "model_id": model_id,
        "deep_records": len(deep),
        "tp": tp,
        "fn": fn,
        "recall": tp / len(deep),
        "false_negative_rate": fn / len(deep),
        "unique_missed_pixels": len(locations),
        "unique_missed_blocks": missed_blocks,
        "mean_missed_probability": float(
            missed[probability].mean()
        ),
        "median_missed_probability": float(
            missed[probability].median()
        ),
    })

    for lower, upper in [
        (0.0, 0.1),
        (0.1, 0.2),
        (0.2, 0.3),
        (0.3, 0.4),
        (0.4, 0.5),
    ]:

        count = int((
            (missed[probability] >= lower)
            & (missed[probability] < upper)
        ).sum())

        probability_rows.append({
            "model_id": model_id,
            "lower_probability": lower,
            "upper_probability": upper,
            "missed_records": count,
        })

    print(
        f"{model_id}: TP={tp}, FN={fn}, "
        f"missed_pixels={len(locations)}, "
        f"missed_blocks={missed_blocks}"
    )

summary_df = pd.DataFrame(summary_rows)
locations_df = pd.concat(
    location_frames,
    ignore_index=True,
)

probability_df = pd.DataFrame(probability_rows)

for model_id in MODELS:

    require(
        probability_df.loc[
            probability_df["model_id"] == model_id,
            "missed_records",
        ].sum() == EXPECTED_DEEP[model_id][1],
        "Probability bin count mismatch",
    )

summary_df.to_csv(
    OUT / "deep_error_summary.csv",
    index=False,
    encoding="utf-8-sig",
)

locations_df.to_csv(
    OUT / "missed_deep_locations.csv",
    index=False,
    encoding="utf-8-sig",
)

probability_df.to_csv(
    OUT / "missed_probability_distribution.csv",
    index=False,
    encoding="utf-8-sig",
)

# ==================================================
# 6. SHARED ERRORS BETWEEN MODELS
# ==================================================

all_missed = deep[
    (deep["DT_prediction"] == 0)
    & (deep["RF_prediction"] == 0)
    & (deep["ET_prediction"] == 0)
]

all_missed.to_csv(
    OUT / "deep_missed_by_all_models.csv",
    index=False,
    encoding="utf-8-sig",
)

shared_pixels = len(
    all_missed[["row", "col"]].drop_duplicates()
)

shared_blocks = len(
    all_missed[["block_row", "block_col"]]
    .drop_duplicates()
)

# ==================================================
# 7. FINAL AUDIT
# ==================================================

require(
    input_hash == sha256(INPUT_FILE),
    "Prediction source file changed",
)

require(
    sha256(TEST_FILE) == manifest["test_sha256"],
    "Testing CSV changed",
)

report = {
    "raster_verification_pass": raster_pass,
    "verified_records": int(audit_df["samples"].sum()),
    "depth_tolerance_m": DEPTH_TOLERANCE,
    "coordinate_tolerance_m": COORD_TOLERANCE,
    "max_depth_error_m": float(
        audit_df["max_depth_error_m"].max()
    ),
    "max_coordinate_error_m": float(
        audit_df["max_coordinate_error_m"].max()
    ),
    "deep_records": len(deep),
    "unique_deep_pixels": len(
        deep[["row", "col"]].drop_duplicates()
    ),
    "unique_deep_blocks": len(
        deep[["block_row", "block_col"]].drop_duplicates()
    ),
    "missed_by_all_models_records": len(all_missed),
    "missed_by_all_models_pixels": shared_pixels,
    "missed_by_all_models_blocks": shared_blocks,
    "block_size_pixels": BLOCK_SIZE,
    "source_prediction_sha256": input_hash,
}

with open(
    OUT / "raster_deep_manifest.json",
    "w",
    encoding="utf-8",
) as f:

    json.dump(report, f, indent=2)

print("\nDEEP ERROR SUMMARY:")
print(summary_df.round(6).to_string(index=False))

print("\nSHARED ERRORS:")
print("Records missed by all:", len(all_missed))
print("Pixels missed by all:", shared_pixels)
print("Blocks missed by all:", shared_blocks)

print("\nOUTPUT:", OUT)
print("RASTER AND DEEP AUDIT: PASS")
