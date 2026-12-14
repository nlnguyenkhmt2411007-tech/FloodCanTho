
from pathlib import Path
from datetime import datetime
import json

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from sklearn.metrics import (
    confusion_matrix,
    roc_curve,
    roc_auc_score,
    precision_recall_curve,
    average_precision_score,
)

# ==================================================
# 1. PATHS AND CONFIGURATION
# ==================================================

ROOT = Path(__file__).resolve().parents[2]

RUN_DIR = (
    ROOT / "reports" / "chapter5"
    / "20261206_215045_359222"
)

PREDICTIONS_FILE = RUN_DIR / "test_predictions.csv"
MANIFEST_FILE = RUN_DIR / "evaluation_manifest.json"

MODELS = {
    "DT": "Decision Tree",
    "RF": "Random Forest",
    "ET": "Extra Trees",
}

THRESHOLD = 0.50

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.titlesize": 13,
    "axes.labelsize": 11,
    "figure.dpi": 150,
    "savefig.dpi": 300,
})

# ==================================================
# 2. LOAD AND VERIFY RESULTS
# ==================================================

print("CHAPTER 5 - VISUALIZATION")

df = pd.read_csv(
    PREDICTIONS_FILE,
    float_precision="round_trip",
)

with open(MANIFEST_FILE, encoding="utf-8") as f:
    manifest = json.load(f)

metrics = {
    r["model_id"]: r
    for r in manifest["results"]
}

y = df["reference_label"].to_numpy(dtype=int)

if (
    len(y) != 60000
    or y.sum() != 964
    or not np.isin(y, [0, 1]).all()
):
    raise ValueError("Invalid Testing labels")

if not manifest["all_original_metrics_match"]:
    raise ValueError("Original evaluation audit failed")

if manifest["probability_threshold"] != THRESHOLD:
    raise ValueError("Decision threshold mismatch")

scores = {}
matrices = {}

for model_id, name in MODELS.items():

    p = df[f"{model_id}_probability"].to_numpy(
        dtype=float
    )

    pred = (p >= THRESHOLD).astype(int)

    saved_pred = df[
        f"{model_id}_prediction"
    ].to_numpy(dtype=int)

    if not np.isfinite(p).all():
        raise ValueError(f"{model_id}: Invalid scores")

    if not np.array_equal(pred, saved_pred):
        raise ValueError(f"{model_id}: Prediction mismatch")

    cm = confusion_matrix(
        y, pred, labels=[0, 1]
    )

    expected = metrics[model_id]

    expected_cm = np.array([
        [expected["tn"], expected["fp"]],
        [expected["fn"], expected["tp"]],
    ])

    if not np.array_equal(cm, expected_cm):
        raise ValueError(f"{model_id}: Matrix mismatch")

    auc = roc_auc_score(y, p)
    ap = average_precision_score(y, p)

    if not np.isclose(
        auc, expected["roc_auc"],
        rtol=0, atol=1e-8
    ):
        raise ValueError(f"{model_id}: AUC mismatch")

    if not np.isclose(
        ap, expected["average_precision"],
        rtol=0, atol=1e-8
    ):
        raise ValueError(f"{model_id}: AP mismatch")

    scores[model_id] = p
    matrices[model_id] = cm

    print(f"{model_id}: VERIFIED")

# Create a separate output folder
timestamp = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

OUT = RUN_DIR / f"figures_{timestamp}"
OUT.mkdir(parents=True, exist_ok=False)


def save_figure(fig, filename):

    path = OUT / filename

    fig.savefig(
        path,
        dpi=300,
        bbox_inches="tight",
        facecolor="white",
    )

    plt.close(fig)

    print("SAVED:", path.name)


# ==================================================
# 3. CONFUSION MATRICES
# ==================================================

for model_id, name in MODELS.items():

    cm = matrices[model_id]

    normalized = (
        cm / cm.sum(axis=1, keepdims=True)
    )

    fig, ax = plt.subplots(figsize=(6, 5))

    im = ax.imshow(
        normalized,
        cmap="Blues",
        vmin=0,
        vmax=1,
    )

    for i in range(2):
        for j in range(2):

            color = (
                "white"
                if normalized[i, j] > 0.6
                else "black"
            )

            ax.text(
                j, i,
                f"{cm[i, j]:,}\n"
                f"({normalized[i, j]:.2%})",
                ha="center",
                va="center",
                color=color,
                fontsize=13,
                fontweight="bold",
            )

    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])

    ax.set_xticklabels(["Lớp 0", "Lớp 1"])
    ax.set_yticklabels(["Lớp 0", "Lớp 1"])

    ax.set_xlabel("Nhãn dự đoán")
    ax.set_ylabel("Nhãn tham chiếu")

    ax.set_title(
        f"Ma trận nhầm lẫn - {name}\n"
        "Testing V2, ngưỡng 0,50"
    )

    fig.colorbar(
        im, ax=ax,
        label="Tỷ lệ theo lớp tham chiếu"
    )

    save_figure(
        fig,
        f"confusion_matrix_{model_id.lower()}.png"
    )

# ==================================================
# 4. ROC CURVES
# ==================================================

fig, ax = plt.subplots(figsize=(7, 6))

for model_id, name in MODELS.items():

    p = scores[model_id]

    fpr, tpr, _ = roc_curve(y, p)
    auc = roc_auc_score(y, p)

    ax.plot(
        fpr, tpr,
        linewidth=2,
        label=f"{name} (AUC = {auc:.4f})",
    )

ax.plot(
    [0, 1], [0, 1],
    linestyle="--",
    color="gray",
    label="Baseline (AUC = 0.5000)",
)

ax.set_xlim(0, 1)
ax.set_ylim(0, 1.02)

ax.set_xlabel("False Positive Rate")
ax.set_ylabel("True Positive Rate")
ax.set_title("Đường cong ROC trên Testing V2")

ax.grid(alpha=0.25)
ax.legend(loc="lower right")

save_figure(fig, "roc_curves.png")

# ==================================================
# 5. PRECISION-RECALL CURVES
# ==================================================

fig, ax = plt.subplots(figsize=(7, 6))

for model_id, name in MODELS.items():

    p = scores[model_id]

    precision, recall, _ = (
        precision_recall_curve(y, p)
    )

    ap = average_precision_score(y, p)

    ax.step(
        recall,
        precision,
        where="post",
        linewidth=2,
        label=f"{name} (AP = {ap:.4f})",
    )

prevalence = y.mean()

ax.axhline(
    prevalence,
    linestyle="--",
    color="gray",
    label=f"Baseline ({prevalence:.4f})",
)

ax.set_xlim(0, 1)
ax.set_ylim(0, 1.02)

ax.set_xlabel("Recall")
ax.set_ylabel("Precision")

ax.set_title(
    "Đường cong Precision-Recall trên Testing V2"
)

ax.grid(alpha=0.25)
ax.legend()

save_figure(
    fig,
    "precision_recall_curves.png"
)

# ==================================================
# 6. METRICS COMPARISON
# ==================================================

fields = [
    "precision",
    "recall",
    "f1_score",
    "balanced_accuracy",
    "roc_auc",
    "average_precision",
]

labels = [
    "Precision",
    "Recall",
    "F1-score",
    "Balanced\nAccuracy",
    "ROC-AUC",
    "Average\nPrecision",
]

fig, ax = plt.subplots(figsize=(12, 6))

x = np.arange(len(fields))
width = 0.23

for i, (model_id, name) in enumerate(
    MODELS.items()
):

    values = [
        metrics[model_id][field] * 100
        for field in fields
    ]

    bars = ax.bar(
        x + (i - 1) * width,
        values,
        width,
        label=name,
    )

    ax.bar_label(
        bars,
        fmt="%.1f",
        padding=3,
        fontsize=8,
    )

ax.set_xticks(x)
ax.set_xticklabels(labels)

ax.set_ylim(0, 100)
ax.set_ylabel("Giá trị (%)")

ax.set_title(
    "So sánh hiệu năng ba mô hình học máy V2"
)

ax.legend()
ax.grid(axis="y", alpha=0.25)
ax.set_axisbelow(True)

save_figure(
    fig,
    "model_metrics_comparison.png"
)

# ==================================================
# 7. FINISH
# ==================================================

print("\nOUTPUT:", OUT)

print(
    "TOTAL PNG FILES:",
    len(list(OUT.glob("*.png")))
)

print("VISUALIZATION: PASS")
