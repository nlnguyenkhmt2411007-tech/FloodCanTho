from pathlib import Path
from datetime import datetime
from itertools import combinations
import hashlib
import json

import numpy as np
import pandas as pd

from scipy.spatial import cKDTree

# ==================================================
# 1. CONFIGURATION
# ==================================================

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "processed"

RUN = (
    ROOT / "reports" / "chapter5"
    / "20261206_215045_359222"
)

SOURCE = RUN / "test_predictions.csv"

DEEP_MANIFEST = (
    RUN / "raster_deep_audit_20261206_221219_714921"
    / "raster_deep_manifest.json"
)

MODELS = ["DT", "RF", "ET"]
SCENARIOS = [2, 5, 10, 20, 50, 100]

XY = ["x_3857", "y_3857"]
PIXELS = ["row", "col"]
PERIOD = "return_period_years"

BLOCK_SIZE = 200
DEPTH_THRESHOLD = 0.30

BINS = [0, 25, 50, 100, 200, 500, 1000, np.inf]

LABELS = [
    "0-25", "25-50", "50-100",
    "100-200", "200-500",
    "500-1000", ">=1000"
]

THRESHOLDS = [0, 25, 50, 100, 200]

D1 = "distance_train_m_approx"
D2 = "distance_positive_train_m_approx"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_csv(frame, filename):
    frame.to_csv(
        OUT / filename,
        index=False,
        encoding="utf-8-sig",
    )


print("CHAPTER 5 - SPATIAL GENERALIZATION")

# ==================================================
# 2. VERIFY INPUT DATA
# ==================================================

paths = {
    "Training": DATA / "train_dataset_v2.csv",
    "Validation": DATA / "validation_dataset_v2.csv",
    "Testing": DATA / "test_dataset_v2.csv",
    "Predictions": SOURCE,
}

hashes_before = {
    name: sha256(path)
    for name, path in paths.items()
}

frames = {
    name: pd.read_csv(
        path, float_precision="round_trip"
    )
    for name, path in paths.items()
}

train = frames["Training"]
valid = frames["Validation"]
test = frames["Testing"]
df = frames["Predictions"].copy()

with open(
    RUN / "evaluation_manifest.json",
    encoding="utf-8",
) as f:
    manifest = json.load(f)

with open(DEEP_MANIFEST, encoding="utf-8") as f:
    deep_manifest = json.load(f)

require(
    deep_manifest["raster_verification_pass"],
    "Raster audit failed",
)

require(
    hashes_before["Predictions"]
    == deep_manifest["source_prediction_sha256"],
    "Prediction file hash mismatch",
)

require(
    hashes_before["Testing"]
    == manifest["test_sha256"],
    "Testing file hash mismatch",
)

expected = {
    "Training": (120000, 20000),
    "Validation": (60000, 10000),
    "Testing": (60000, 10000),
}

pixel_sets = {}
block_sets = {}
xy_sets = {}

for name, (records, locations) in expected.items():

    data = frames[name]

    required = PIXELS + XY + [PERIOD, "depth_m"]

    require(
        set(required).issubset(data.columns),
        f"{name}: missing columns",
    )

    require(
        len(data) == records,
        f"{name}: record count mismatch",
    )

    require(
        np.isfinite(
            data[required].to_numpy(dtype=float)
        ).all(),
        f"{name}: invalid data",
    )

    require(
        (data["depth_m"] >= 0).all(),
        f"{name}: negative depth",
    )

    require(
        ((data[PIXELS] % 1 == 0)
         & (data[PIXELS] >= 0)).all().all(),
        f"{name}: invalid pixel indices",
    )

    require(
        not data.duplicated(
            PIXELS + [PERIOD]
        ).any(),
        f"{name}: duplicate records",
    )

    require(
        set(data[PERIOD]) == set(SCENARIOS),
        f"{name}: scenario mismatch",
    )

    loc = data[
        PIXELS + XY
    ].drop_duplicates()

    require(
        len(loc) == locations
        and not loc.duplicated(PIXELS).any()
        and not loc.duplicated(XY).any(),
        f"{name}: invalid locations",
    )

    pixel_sets[name] = set(
        map(tuple, loc[PIXELS].to_numpy())
    )

    xy_sets[name] = set(
        map(tuple, loc[XY].to_numpy())
    )

    block_sets[name] = {
        (int(r) // BLOCK_SIZE, int(c) // BLOCK_SIZE)
        for r, c in pixel_sets[name]
    }

    print(
        f"{name}: records={records}, "
        f"pixels={locations}, "
        f"sampled_blocks={len(block_sets[name])}"
    )

# ==================================================
# 3. SPATIAL SPLIT AUDIT
# ==================================================

overlap_rows = []

for a, b in combinations(expected, 2):

    result = {
        "split_a": a,
        "split_b": b,
        "shared_pixels": len(
            pixel_sets[a] & pixel_sets[b]
        ),
        "shared_coordinates": len(
            xy_sets[a] & xy_sets[b]
        ),
        "shared_blocks": len(
            block_sets[a] & block_sets[b]
        ),
    }

    require(
        result["shared_pixels"] == 0
        and result["shared_coordinates"] == 0
        and result["shared_blocks"] == 0,
        f"Spatial overlap: {a} / {b}",
    )

    overlap_rows.append(result)

print("\nSPATIAL SPLIT AUDIT:")
print(pd.DataFrame(overlap_rows).to_string(index=False))

# ==================================================
# 4. CALCULATE NEAREST TRAINING DISTANCES
# ==================================================

fields = PIXELS + XY + [PERIOD, "depth_m"]

require(
    np.array_equal(
        df[fields].to_numpy(),
        test[fields].to_numpy(),
    ),
    "Testing and prediction records differ",
)

require(
    np.array_equal(
        df["reference_label"].to_numpy(),
        (df["depth_m"] >= DEPTH_THRESHOLD)
        .astype(int).to_numpy(),
    ),
    "Reference label mismatch",
)

train_xy = train[XY].drop_duplicates().to_numpy()

tree = cKDTree(train_xy)

df[D1], _ = tree.query(
    df[XY].to_numpy(), k=1
)

df[D2] = np.nan

positive_counts = {}

for period in SCENARIOS:

    positive_train = train.loc[
        (train[PERIOD] == period)
        & (train["depth_m"] >= DEPTH_THRESHOLD),
        XY,
    ].drop_duplicates()

    require(
        not positive_train.empty,
        f"No positive training samples: {period}",
    )

    positive_counts[str(period)] = len(positive_train)

    positive_tree = cKDTree(
        positive_train.to_numpy()
    )

    mask = df[PERIOD] == period

    distances, _ = positive_tree.query(
        df.loc[mask, XY].to_numpy(),
        k=1,
    )

    df.loc[mask, D2] = distances

require(
    np.isfinite(df[[D1, D2]]).all().all(),
    "Invalid distance values",
)

require(
    (df[D1] > 0).all(),
    "Zero train-test distance",
)

require(
    (df[D2] + 1e-8 >= df[D1]).all(),
    "Inconsistent nearest distances",
)

print("\nDISTANCES: PASS")

# ==================================================
# 5. OUTPUT DIRECTORY
# ==================================================

OUT = RUN / (
    "spatial_analysis_"
    + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
)

OUT.mkdir(parents=True, exist_ok=False)

save_csv(
    pd.DataFrame(overlap_rows),
    "spatial_split_audit.csv",
)

# ==================================================
# 6. EVALUATION FUNCTION
# ==================================================

def ratio(a, b):
    return float(a / b) if b else None


def metrics(data, model):

    y = data["reference_label"]
    pred = data[f"{model}_prediction"]

    tn = int(((y == 0) & (pred == 0)).sum())
    fp = int(((y == 0) & (pred == 1)).sum())
    fn = int(((y == 1) & (pred == 0)).sum())
    tp = int(((y == 1) & (pred == 1)).sum())

    return {
        "records": len(data),
        "unique_pixels": len(
            data[PIXELS].drop_duplicates()
        ),
        "class1": tp + fn,
        "positive_rate": ratio(tp + fn, len(data)),
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp,
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1_score": ratio(
            2 * tp, 2 * tp + fp + fn
        ),
    }


reference = {
    r["model_id"]: r
    for r in manifest["results"]
}

for model in MODELS:

    result = metrics(df, model)

    for key in ["tn", "fp", "fn", "tp"]:

        require(
            result[key] == reference[model][key],
            f"{model}: original counts mismatch",
        )

    require(
        np.array_equal(
            df[f"{model}_prediction"].to_numpy(),
            (df[f"{model}_probability"] >= 0.5)
            .astype(int).to_numpy(),
        ),
        f"{model}: threshold mismatch",
    )

    print(f"{model}: VERIFIED")

# ==================================================
# 7. DISTANCE BANDS
# ==================================================

df["distance_band"] = pd.cut(
    df[D1],
    bins=BINS,
    labels=LABELS,
    right=False,
)

distance_rows = []

for band in LABELS:

    subset = df[df["distance_band"] == band]

    for model in MODELS:

        distance_rows.append({
            "model_id": model,
            "distance_band_m_approx": band,
            **metrics(subset, model),
        })

distance_df = pd.DataFrame(distance_rows)

for model in MODELS:

    subset = distance_df[
        distance_df["model_id"] == model
    ]

    for key in ["tn", "fp", "fn", "tp"]:

        require(
            subset[key].sum() == reference[model][key],
            f"{model}: distance group count mismatch",
        )

save_csv(distance_df, "metrics_by_distance.csv")

# ==================================================
# 8. MINIMUM DISTANCE SENSITIVITY
# ==================================================

buffer_rows = []

for minimum in THRESHOLDS:

    subset = df[df[D1] >= minimum]

    for model in MODELS:

        buffer_rows.append({
            "model_id": model,
            "minimum_distance_m_approx": minimum,
            "retained_percent": (
                100 * len(subset) / len(df)
            ),
            **metrics(subset, model),
        })

buffer_df = pd.DataFrame(buffer_rows)

save_csv(
    buffer_df,
    "minimum_distance_sensitivity.csv",
)

# ==================================================
# 9. TP AND FN DISTANCE COMPARISON
# ==================================================

def describe_distances(group, label, model):

    result = {
        "model_id": model,
        "group": label,
        "records": len(group),
        "unique_pixels": len(
            group[PIXELS].drop_duplicates()
        ),
    }

    for field in [D1, D2]:

        values = group[field]

        for name, value in [
            ("min", values.min()),
            ("mean", values.mean()),
            ("median", values.median()),
            ("p90", values.quantile(0.90)),
            ("max", values.max()),
        ]:

            result[f"{field}_{name}"] = (
                float(value)
                if pd.notna(value) else None
            )

    return result


comparison_rows = []

positive = df[df["reference_label"] == 1]
deep = df[df["depth_m"] >= 1.00]

require(len(deep) == 53, "Deep count mismatch")

for model in MODELS:

    pred = f"{model}_prediction"

    groups = {
        "TP": positive[positive[pred] == 1],
        "FN": positive[positive[pred] == 0],
        "DEEP_TP": deep[deep[pred] == 1],
        "DEEP_FN": deep[deep[pred] == 0],
    }

    for label, group in groups.items():

        comparison_rows.append(
            describe_distances(
                group, label, model
            )
        )

shared = deep[
    (deep["DT_prediction"] == 0)
    & (deep["RF_prediction"] == 0)
    & (deep["ET_prediction"] == 0)
]

require(
    len(shared)
    == deep_manifest["missed_by_all_models_records"],
    "Shared error count mismatch",
)

comparison_rows.append(
    describe_distances(
        shared, "DEEP_FN_SHARED", "ALL"
    )
)

comparison_df = pd.DataFrame(comparison_rows)

save_csv(
    comparison_df,
    "tp_fn_distance_summary.csv",
)

save_csv(
    shared,
    "shared_deep_errors_with_distance.csv",
)

save_csv(
    df,
    "test_predictions_with_distance.csv",
)

# ==================================================
# 10. FINAL AUDIT
# ==================================================

require(
    all(
        sha256(path) == hashes_before[name]
        for name, path in paths.items()
    ),
    "Source files changed",
)

summary = {
    "all_spatial_overlaps_zero": True,
    "original_confusion_matrices_match": True,
    "source_files_unchanged": True,
    "block_size_pixels": BLOCK_SIZE,
    "train_pixels": len(train_xy),
    "test_pixels": len(df[PIXELS].drop_duplicates()),
    "training_positive_pixels_by_scenario":
        positive_counts,
    "minimum_distance_m_approx":
        float(df[D1].min()),
    "median_distance_m_approx":
        float(df[D1].median()),
    "p90_distance_m_approx":
        float(df[D1].quantile(0.90)),
    "maximum_distance_m_approx":
        float(df[D1].max()),
    "source_sha256": hashes_before,
    "limitations": [
        "Planar EPSG:3857 approximate distances.",
        "Six scenarios reuse spatial locations.",
        "Distance to sampled points, not blocks.",
        "No new split, buffer holdout or retraining.",
        "Descriptive analysis, not causal evidence.",
        "Training provenance not independently verified.",
        "Labels come from simulated raster data.",
    ],
}

with open(
    OUT / "spatial_manifest.json",
    "w",
    encoding="utf-8",
) as f:
    json.dump(summary, f, indent=2)

print("\nDISTANCE SUMMARY:")
print(json.dumps(summary, indent=2))

print("\nMETRICS BY DISTANCE:")
print(
    distance_df[[
        "model_id",
        "distance_band_m_approx",
        "records",
        "class1",
        "precision",
        "recall",
        "f1_score",
    ]].round(4).to_string(index=False)
)

print("\nMINIMUM DISTANCE SENSITIVITY:")
print(
    buffer_df[[
        "model_id",
        "minimum_distance_m_approx",
        "retained_percent",
        "class1",
        "recall",
        "f1_score",
    ]].round(4).to_string(index=False)
)

print("\nTP / FN DISTANCE COMPARISON:")
print(
    comparison_df[[
        "model_id",
        "group",
        "records",
        "unique_pixels",
        D1 + "_median",
        D2 + "_median",
    ]].round(4).to_string(index=False)
)

print("\nOUTPUT:", OUT)
print("SOURCE FILES UNCHANGED: OK")
print("SPATIAL ANALYSIS: PASS")
