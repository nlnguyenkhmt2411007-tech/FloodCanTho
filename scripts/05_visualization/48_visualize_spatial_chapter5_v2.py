from pathlib import Path
from datetime import datetime
import json
import hashlib

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "processed"

RUN = (
    ROOT / "reports" / "chapter5"
    / "20261206_215045_359222"
)

SPATIAL = (
    RUN / "spatial_analysis_20261206_221906_849398"
)

MODELS = {
    "DT": "Decision Tree",
    "RF": "Random Forest",
    "ET": "Extra Trees",
}

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "savefig.dpi": 300,
})


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


print("CHAPTER 5 - SPATIAL VISUALIZATION")

with open(
    SPATIAL / "spatial_manifest.json",
    encoding="utf-8",
) as f:
    manifest = json.load(f)

require(
    manifest["all_spatial_overlaps_zero"]
    and manifest["original_confusion_matrices_match"],
    "Spatial audit failed",
)

splits = {}

for name, filename, expected in [
    ("Training", "train_dataset_v2.csv", 20000),
    ("Validation", "validation_dataset_v2.csv", 10000),
    ("Testing", "test_dataset_v2.csv", 10000),
]:

    path = DATA / filename

    require(
        sha256(path) == manifest["source_sha256"][name],
        f"{name}: source hash mismatch",
    )

    points = pd.read_csv(
        path, usecols=["row", "col"]
    ).drop_duplicates()

    require(
        len(points) == expected,
        f"{name}: pixel count mismatch",
    )

    splits[name] = points

distance = pd.read_csv(
    SPATIAL / "metrics_by_distance.csv"
)

predictions = pd.read_csv(
    SPATIAL / "test_predictions_with_distance.csv"
)

require(
    len(predictions) == 60000,
    "Invalid prediction count",
)

deep = predictions.loc[
    predictions["depth_m"] >= 1.0
].copy()

shared = deep.loc[
    (deep["DT_prediction"] == 0)
    & (deep["RF_prediction"] == 0)
    & (deep["ET_prediction"] == 0)
].copy()

deep_pixels = deep[
    ["row", "col"]
].drop_duplicates()

shared_pixels = shared[
    ["row", "col"]
].drop_duplicates()

require(
    len(deep) == 53
    and len(deep_pixels) == 14
    and len(shared) == 41
    and len(shared_pixels) == 10,
    "Deep error count mismatch",
)

print("INPUT DATA: VERIFIED")

OUT = RUN / (
    "spatial_figures_"
    + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
)

OUT.mkdir(parents=True, exist_ok=False)


def save_figure(fig, filename):

    fig.savefig(
        OUT / filename,
        dpi=300,
        bbox_inches="tight",
        facecolor="white",
    )

    plt.close(fig)

    print("SAVED:", filename)


# ==================================================
# 1. SPATIAL SPLIT
# ==================================================

fig, ax = plt.subplots(figsize=(9, 8))

colors = {
    "Training": "#4477AA",
    "Validation": "#E5A13A",
    "Testing": "#339966",
}

for name, points in splits.items():

    ax.scatter(
        points["col"],
        points["row"],
        s=2,
        alpha=0.65,
        color=colors[name],
        label=f"{name} ({len(points):,} pixel)",
        rasterized=True,
    )

ax.set_aspect("equal")
ax.invert_yaxis()

ax.set_xlabel("Chỉ số cột raster")
ax.set_ylabel("Chỉ số hàng raster")

ax.set_title(
    "Phân bố các pixel được lấy mẫu trong ba tập dữ liệu V2"
)

ax.legend(markerscale=4)
ax.grid(alpha=0.15)

save_figure(
    fig,
    "spatial_split_sampled.png"
)


# ==================================================
# 2. RECALL BY DISTANCE
# ==================================================

bands = [
    "0-25",
    "25-50",
    "50-100",
    "100-200",
    "200-500",
]

x = np.arange(len(bands))

fig, ax = plt.subplots(figsize=(10, 5))

for model_id, name in MODELS.items():

    subset = (
        distance.loc[
            distance["model_id"] == model_id
        ]
        .set_index("distance_band_m_approx")
        .loc[bands]
    )

    ax.plot(
        x,
        subset["recall"] * 100,
        marker="o",
        linewidth=2,
        label=name,
    )

support = (
    distance.loc[
        distance["model_id"] == "DT"
    ]
    .set_index("distance_band_m_approx")
    .loc[bands, "class1"]
)

ax.set_xticks(x)

ax.set_xticklabels([
    f"{band}\n(n1={int(n)})"
    for band, n in zip(bands, support)
])

ax.set_xlabel(
    "Khoảng cách đến Training (m xấp xỉ)"
)

ax.set_ylabel("Recall lớp 1 (%)")
ax.set_ylim(0, 100)

ax.set_title(
    "Recall theo khoảng cách đến điểm Training gần nhất"
)

ax.grid(alpha=0.25)
ax.legend()

save_figure(
    fig,
    "recall_by_distance.png"
)


# ==================================================
# 3. SHARED DEEP FLOOD ERROR LOCATIONS
# ==================================================

fig, ax = plt.subplots(figsize=(9, 8))

test = splits["Testing"]

ax.scatter(
    test["col"],
    test["row"],
    s=3,
    color="lightgray",
    alpha=0.5,
    label="Pixel Testing",
)

other_deep = deep_pixels.merge(
    shared_pixels,
    on=["row", "col"],
    how="left",
    indicator=True,
)

other_deep = other_deep.loc[
    other_deep["_merge"] == "left_only"
]

ax.scatter(
    other_deep["col"],
    other_deep["row"],
    s=60,
    color="#4477AA",
    edgecolors="white",
    label="Pixel ngập sâu còn lại (4)",
    zorder=3,
)

ax.scatter(
    shared_pixels["col"],
    shared_pixels["row"],
    s=75,
    marker="x",
    color="#C43D3D",
    linewidths=2,
    label="Pixel có FN chung (10)",
    zorder=4,
)

ax.set_aspect("equal")
ax.invert_yaxis()

ax.set_xlabel("Chỉ số cột raster")
ax.set_ylabel("Chỉ số hàng raster")

ax.set_title(
    "Phân bố pixel ngập sâu có sai số chung\n"
    "41 bản ghi tại 10 pixel"
)

ax.legend()
ax.grid(alpha=0.15)

save_figure(
    fig,
    "deep_shared_error_locations.png"
)

require(
    len(list(OUT.glob("*.png"))) == 3,
    "Unexpected figure count",
)

print("\nOUTPUT:", OUT)
print("TOTAL PNG FILES: 3")
print("SPATIAL VISUALIZATION: PASS")
