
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
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    balanced_accuracy_score,
    roc_auc_score,
    average_precision_score,
)

# ==================================================
# 1. CONFIGURATION
# ==================================================

ROOT = Path(__file__).resolve().parents[2]

RUN_DIR = (
    ROOT / "reports" / "chapter5"
    / "20261206_215045_359222"
)

INPUT_FILE = RUN_DIR / "test_predictions.csv"
MANIFEST_FILE = RUN_DIR / "evaluation_manifest.json"

MODELS = {
    "DT": "Decision Tree",
    "RF": "Random Forest",
    "ET": "Extra Trees",
}

SCENARIOS = {
    2: 57,
    5: 75,
    10: 126,
    20: 186,
    50: 251,
    100: 269,
}

DEPTH_GROUPS = [
    ("A", "0-0.05 m", 0.00, 0.05),
    ("B", "0.05-0.30 m", 0.05, 0.30),
    ("C", "0.30-0.50 m", 0.30, 0.50),
    ("D", "0.50-1.00 m", 0.50, 1.00),
    ("E", ">=1.00 m", 1.00, np.inf),
]

DEPTH_THRESHOLD = 0.30
PROB_THRESHOLD = 0.50

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "savefig.dpi": 300,
})

# ==================================================
# 2. LOAD AND VERIFY
# ==================================================

print("CHAPTER 5 - SCENARIO AND DEPTH ANALYSIS")

df = pd.read_csv(
    INPUT_FILE,
    float_precision="round_trip",
)

with open(MANIFEST_FILE, encoding="utf-8") as f:
    manifest = json.load(f)

reference = {
    r["model_id"]: r
    for r in manifest["results"]
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


require(len(df) == 60000, "Invalid sample count")

require(
    manifest["all_original_metrics_match"],
    "Original audit failed",
)

require(
    manifest["depth_threshold_m"] == DEPTH_THRESHOLD
    and manifest["probability_threshold"] == PROB_THRESHOLD,
    "Threshold mismatch",
)

require(
    np.isfinite(df["depth_m"]).all()
    and (df["depth_m"] >= 0).all(),
    "Invalid depth values",
)

require(
    set(df["return_period_years"]) == set(SCENARIOS),
    "Invalid scenario values",
)

require(
    not df.duplicated(
        ["row", "col", "return_period_years"]
    ).any(),
    "Duplicate records",
)

require(
    len(df[["row", "col"]].drop_duplicates()) == 10000,
    "Invalid pixel count",
)

y = df["reference_label"].to_numpy()

require(
    np.array_equal(
        y,
        (df["depth_m"] >= DEPTH_THRESHOLD).astype(int),
    ),
    "Reference label mismatch",
)

require(y.sum() == 964, "Invalid positive count")

for model_id in MODELS:

    p = df[f"{model_id}_probability"].to_numpy()
    pred = df[f"{model_id}_prediction"].to_numpy()

    require(
        np.isfinite(p).all()
        and ((p >= 0) & (p <= 1)).all(),
        f"{model_id}: invalid probabilities",
    )

    require(
        np.array_equal(
            pred,
            (p >= PROB_THRESHOLD).astype(int),
        ),
        f"{model_id}: prediction mismatch",
    )

    cm = confusion_matrix(
        y, pred, labels=[0, 1]
    ).ravel()

    expected = [
        reference[model_id][key]
        for key in ("tn", "fp", "fn", "tp")
    ]

    require(
        np.array_equal(cm, expected),
        f"{model_id}: confusion matrix mismatch",
    )

    print(f"{model_id}: VERIFIED")

print("INPUT DATA: PASS")

# ==================================================
# 3. OUTPUT DIRECTORY
# ==================================================

timestamp = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

OUT = RUN_DIR / f"analysis_{timestamp}"

OUT.mkdir(
    parents=True,
    exist_ok=False,
)

# ==================================================
# 4. EVALUATION FUNCTION
# ==================================================

def calculate_metrics(y_true, y_pred, probabilities):

    tn, fp, fn, tp = map(
        int,
        confusion_matrix(
            y_true,
            y_pred,
            labels=[0, 1],
        ).ravel(),
    )

    return {
        "samples": len(y_true),
        "class0": tn + fp,
        "class1": tp + fn,
        "accuracy": accuracy_score(
            y_true, y_pred
        ),
        "precision": precision_score(
            y_true, y_pred, zero_division=0
        ),
        "recall": recall_score(
            y_true, y_pred, zero_division=0
        ),
        "f1_score": f1_score(
            y_true, y_pred, zero_division=0
        ),
        "specificity": (
            tn / (tn + fp)
            if tn + fp > 0 else np.nan
        ),
        "balanced_accuracy":
            balanced_accuracy_score(
                y_true, y_pred
            ),
        "roc_auc": roc_auc_score(
            y_true, probabilities
        ),
        "average_precision":
            average_precision_score(
                y_true, probabilities
            ),
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp,
        "false_negative_rate": (
            fn / (fn + tp)
            if fn + tp > 0 else np.nan
        ),
        "false_positive_rate": (
            fp / (fp + tn)
            if fp + tn > 0 else np.nan
        ),
    }

# ==================================================
# 5. ANALYSIS BY RETURN PERIOD
# ==================================================

scenario_rows = []

for scenario, expected_positive in SCENARIOS.items():

    subset = df[
        df["return_period_years"] == scenario
    ]

    actual = subset["reference_label"]

    require(
        len(subset) == 10000,
        f"Scenario {scenario}: invalid sample count",
    )

    require(
        actual.sum() == expected_positive,
        f"Scenario {scenario}: invalid label count",
    )

    for model_id in MODELS:

        result = calculate_metrics(
            actual,
            subset[f"{model_id}_prediction"],
            subset[f"{model_id}_probability"],
        )

        result["model_id"] = model_id
        result["return_period_years"] = scenario

        scenario_rows.append(result)

scenario_df = pd.DataFrame(scenario_rows)

require(
    len(scenario_df) == 18,
    "Expected 18 scenario results",
)

for model_id in MODELS:

    subset = scenario_df[
        scenario_df["model_id"] == model_id
    ]

    for key in ("tn", "fp", "fn", "tp"):

        require(
            subset[key].sum()
            == reference[model_id][key],
            f"{model_id}: scenario total mismatch",
        )

scenario_df.to_csv(
    OUT / "metrics_by_scenario.csv",
    index=False,
    encoding="utf-8-sig",
)

print("\nRESULTS BY SCENARIO:")

print(
    scenario_df[
        [
            "model_id",
            "return_period_years",
            "class1",
            "precision",
            "recall",
            "f1_score",
            "fp",
            "fn",
            "tp",
        ]
    ].to_string(index=False)
)

print("\nSCENARIO ANALYSIS: PASS")

# ==================================================
# 6. ANALYSIS BY DEPTH
# ==================================================

depth_rows = []

for group, label, lower, upper in DEPTH_GROUPS:

    subset = df[
        (df["depth_m"] >= lower)
        & (df["depth_m"] < upper)
    ]

    actual = subset["reference_label"]

    for model_id in MODELS:

        pred = subset[f"{model_id}_prediction"]

        tn, fp, fn, tp = map(
            int,
            confusion_matrix(
                actual,
                pred,
                labels=[0, 1],
            ).ravel(),
        )

        depth_rows.append({
            "model_id": model_id,
            "depth_group": group,
            "depth_interval": label,
            "samples": len(subset),
            "class0": tn + fp,
            "class1": tp + fn,
            "tn": tn,
            "fp": fp,
            "fn": fn,
            "tp": tp,
            "recall": (
                tp / (tp + fn)
                if tp + fn > 0 else np.nan
            ),
            "false_negative_rate": (
                fn / (tp + fn)
                if tp + fn > 0 else np.nan
            ),
            "false_positive_rate": (
                fp / (fp + tn)
                if fp + tn > 0 else np.nan
            ),
        })

depth_df = pd.DataFrame(depth_rows)

require(
    len(depth_df) == 15,
    "Expected 15 depth results",
)

for model_id in MODELS:

    subset = depth_df[
        depth_df["model_id"] == model_id
    ]

    require(
        subset["samples"].sum() == 60000,
        f"{model_id}: depth sample mismatch",
    )

    for key in ("tn", "fp", "fn", "tp"):

        require(
            subset[key].sum()
            == reference[model_id][key],
            f"{model_id}: depth total mismatch",
        )

depth_df.to_csv(
    OUT / "metrics_by_depth.csv",
    index=False,
    encoding="utf-8-sig",
)

print("\nRESULTS BY DEPTH:")

print(
    depth_df[
        [
            "model_id",
            "depth_interval",
            "samples",
            "fp",
            "fn",
            "tp",
            "recall",
            "false_positive_rate",
        ]
    ].to_string(index=False)
)

print("\nDEPTH ANALYSIS: PASS")

# ==================================================
# 7. VISUALIZATION
# ==================================================

def save_figure(fig, filename):

    fig.savefig(
        OUT / filename,
        dpi=300,
        bbox_inches="tight",
        facecolor="white",
    )

    plt.close(fig)

    print("SAVED:", filename)


scenario_values = list(SCENARIOS)
x = np.arange(len(scenario_values))
width = 0.24

# Scenario metrics

for metric, title, filename in [
    (
        "precision",
        "Precision theo kịch bản mưa",
        "precision_by_scenario.png",
    ),
    (
        "recall",
        "Recall theo kịch bản mưa",
        "recall_by_scenario.png",
    ),
    (
        "f1_score",
        "F1-score theo kịch bản mưa",
        "f1_by_scenario.png",
    ),
    (
        "false_negative_rate",
        "Tỷ lệ bỏ sót lớp 1 theo kịch bản mưa",
        "fn_rate_by_scenario.png",
    ),
]:

    fig, ax = plt.subplots(figsize=(10, 5))

    for i, (model_id, name) in enumerate(
        MODELS.items()
    ):

        subset = scenario_df[
            scenario_df["model_id"] == model_id
        ].set_index("return_period_years")

        values = (
            subset.loc[scenario_values, metric]
            .to_numpy() * 100
        )

        bars = ax.bar(
            x + (i - 1) * width,
            values,
            width,
            label=name,
        )

        ax.bar_label(
            bars,
            fmt="%.1f",
            fontsize=8,
            padding=2,
        )

    ax.set_xticks(x)
    ax.set_xticklabels(scenario_values)
    ax.set_xlabel("Chu kỳ lặp (năm)")
    ax.set_ylabel("Tỷ lệ (%)")
    ax.set_ylim(0, 110)
    ax.set_title(title)
    ax.grid(axis="y", alpha=0.25)
    ax.set_axisbelow(True)
    ax.legend()

    save_figure(fig, filename)

# Recall by positive depth groups

fig, ax = plt.subplots(figsize=(9, 5))

positive_groups = ["C", "D", "E"]

x = np.arange(len(positive_groups))

for i, (model_id, name) in enumerate(
    MODELS.items()
):

    subset = depth_df[
        depth_df["model_id"] == model_id
    ].set_index("depth_group")

    values = (
        subset.loc[positive_groups, "recall"]
        .to_numpy() * 100
    )

    bars = ax.bar(
        x + (i - 1) * width,
        values,
        width,
        label=name,
    )

    ax.bar_label(
        bars,
        fmt="%.1f",
        fontsize=9,
        padding=2,
    )

ax.set_xticks(x)
ax.set_xticklabels([
    "0,30-0,50 m",
    "0,50-1,00 m",
    "Từ 1,00 m",
])

ax.set_ylabel("Recall (%)")
ax.set_xlabel("Nhóm độ sâu mô phỏng")
ax.set_ylim(0, 110)
ax.set_title("Khả năng nhận diện lớp 1 theo độ sâu")
ax.legend()
ax.grid(axis="y", alpha=0.25)
ax.set_axisbelow(True)

save_figure(fig, "recall_by_depth.png")

# False positive rate by negative depth groups

fig, ax = plt.subplots(figsize=(8, 5))

negative_groups = ["A", "B"]

x = np.arange(len(negative_groups))

for i, (model_id, name) in enumerate(
    MODELS.items()
):

    subset = depth_df[
        depth_df["model_id"] == model_id
    ].set_index("depth_group")

    values = (
        subset.loc[
            negative_groups,
            "false_positive_rate"
        ].to_numpy() * 100
    )

    bars = ax.bar(
        x + (i - 1) * width,
        values,
        width,
        label=name,
    )

    ax.bar_label(
        bars,
        fmt="%.1f",
        fontsize=9,
        padding=2,
    )

ax.set_xticks(x)
ax.set_xticklabels([
    "0-0,05 m",
    "0,05-0,30 m",
])

ax.set_ylabel("False Positive Rate (%)")
ax.set_xlabel("Nhóm độ sâu mô phỏng")
ax.set_ylim(0, 110)
ax.set_title("Tỷ lệ phân loại nhầm lớp 0 theo độ sâu")
ax.legend()
ax.grid(axis="y", alpha=0.25)
ax.set_axisbelow(True)

save_figure(fig, "fp_rate_by_depth.png")

# ==================================================
# 8. FINISH
# ==================================================

summary = {
    "source": str(INPUT_FILE),
    "depth_threshold_m": DEPTH_THRESHOLD,
    "probability_threshold": PROB_THRESHOLD,
    "scenario_results": len(scenario_df),
    "depth_results": len(depth_df),
    "all_confusion_matrix_totals_match": True,
    "png_files": len(list(OUT.glob("*.png"))),
}

with open(
    OUT / "analysis_manifest.json",
    "w",
    encoding="utf-8",
) as f:

    json.dump(
        summary,
        f,
        indent=2,
        ensure_ascii=False,
    )

print("\nOUTPUT:", OUT)
print("TOTAL PNG FILES:", summary["png_files"])
print("CHAPTER 5 ANALYSIS: PASS")
