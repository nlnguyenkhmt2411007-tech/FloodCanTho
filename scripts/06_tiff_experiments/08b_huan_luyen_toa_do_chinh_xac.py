
from pathlib import Path
import gc
import json
import time

import joblib
import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import (
    RandomForestClassifier,
    ExtraTreesClassifier,
)
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    classification_report,
    ConfusionMatrixDisplay,
)

# ============================================================
# 1. CAU HINH
# ============================================================

from config.paths import ROOT

INPUT_DIR = ROOT / "results_tiff" / "ml_training_ready"
OLD_REPORT = (
    ROOT / "results_tiff" / "ml_experiments_v1"
    / "reports" / "model_comparison_validation.csv"
)

OUTPUT_DIR = ROOT / "results_tiff" / "ml_experiments_v2"

MODEL_DIR = OUTPUT_DIR / "models"
REPORT_DIR = OUTPUT_DIR / "reports"
CHART_DIR = OUTPUT_DIR / "charts"

for folder in [MODEL_DIR, REPORT_DIR, CHART_DIR]:
    folder.mkdir(parents=True, exist_ok=True)

FEATURES = [
    "x_3857",
    "y_3857",
    "return_period_years",
]

TARGET = "flood_label"
LABELS = [0, 1, 2]

SEED = 42
N_JOBS = 4
N_ESTIMATORS = 100
MAX_DEPTH = 20
MIN_SAMPLES_LEAF = 5

# ============================================================
# 2. DOC TRAIN VA VALIDATION
# KHONG DOC TEST
# ============================================================

print("=" * 70)
print("FLOODCANTHO - THI NGHIEM V2 - FLOAT64")
print("=" * 70)

def load_data(filename):

    path = INPUT_DIR / filename

    if not path.exists():
        raise FileNotFoundError(path)

    df = pd.read_csv(
        path,
        usecols=FEATURES + [TARGET],
        dtype={
            "x_3857": "float64",
            "y_3857": "float64",
            "return_period_years": "int16",
            "flood_label": "int8",
        },
    )

    if not np.isfinite(
        df[FEATURES].to_numpy(dtype=np.float64)
    ).all():
        raise ValueError(f"Feature khong hop le: {filename}")

    if not df[TARGET].isin(LABELS).all():
        raise ValueError(f"Nhan khong hop le: {filename}")

    return df


train_df = load_data("train_sample.csv")
val_df = load_data("validation_sample.csv")

X_train = train_df[FEATURES].to_numpy(dtype=np.float64)
y_train = train_df[TARGET].to_numpy(dtype=np.int8)

X_val = val_df[FEATURES].to_numpy(dtype=np.float64)
y_val = val_df[TARGET].to_numpy(dtype=np.int8)

print("Train:", len(X_train))
print("Validation:", len(X_val))
print("Kieu du lieu X:", X_train.dtype)
print("TEST KHONG DUOC SU DUNG")

del train_df, val_df
gc.collect()

# ============================================================
# 3. KHOI TAO MO HINH
# ============================================================

def build_model(name):

    if name == "decision_tree":
        return DecisionTreeClassifier(
            max_depth=MAX_DEPTH,
            min_samples_leaf=MIN_SAMPLES_LEAF,
            random_state=SEED,
        )

    if name == "random_forest":
        return RandomForestClassifier(
            n_estimators=N_ESTIMATORS,
            max_depth=MAX_DEPTH,
            min_samples_leaf=MIN_SAMPLES_LEAF,
            n_jobs=N_JOBS,
            random_state=SEED,
        )

    if name == "extra_trees":
        return ExtraTreesClassifier(
            n_estimators=N_ESTIMATORS,
            max_depth=MAX_DEPTH,
            min_samples_leaf=MIN_SAMPLES_LEAF,
            n_jobs=N_JOBS,
            random_state=SEED,
        )

    raise ValueError(name)


results = []

# ============================================================
# 4. HUAN LUYEN TUNG MO HINH
# ============================================================

for model_name in [
    "decision_tree",
    "random_forest",
    "extra_trees",
]:

    print("\n" + "-" * 70)
    print("DANG HUAN LUYEN:", model_name)
    print("-" * 70)

    model = build_model(model_name)

    start = time.perf_counter()

    model.fit(X_train, y_train)

    training_seconds = time.perf_counter() - start

    y_pred = model.predict(X_val)

    # ========================================================
    # 5. METRICS
    # ========================================================

    accuracy = accuracy_score(y_val, y_pred)

    balanced_accuracy = balanced_accuracy_score(
        y_val, y_pred
    )

    precision_macro = precision_score(
        y_val, y_pred,
        labels=LABELS,
        average="macro",
        zero_division=0,
    )

    recall_macro = recall_score(
        y_val, y_pred,
        labels=LABELS,
        average="macro",
        zero_division=0,
    )

    f1_macro = f1_score(
        y_val, y_pred,
        labels=LABELS,
        average="macro",
        zero_division=0,
    )

    f1_weighted = f1_score(
        y_val, y_pred,
        labels=LABELS,
        average="weighted",
        zero_division=0,
    )

    recalls = recall_score(
        y_val, y_pred,
        labels=LABELS,
        average=None,
        zero_division=0,
    )

    result = {
        "model": model_name,
        "accuracy": accuracy,
        "balanced_accuracy": balanced_accuracy,
        "precision_macro": precision_macro,
        "recall_macro": recall_macro,
        "f1_macro": f1_macro,
        "f1_weighted": f1_weighted,
        "recall_label_0": float(recalls[0]),
        "recall_label_1": float(recalls[1]),
        "recall_label_2": float(recalls[2]),
        "training_seconds": training_seconds,
    }

    results.append(result)

    print(f"Accuracy          : {accuracy:.4f}")
    print(f"Balanced Accuracy : {balanced_accuracy:.4f}")
    print(f"Macro F1          : {f1_macro:.4f}")
    print(f"Weighted F1       : {f1_weighted:.4f}")
    print(f"Recall nhan 2     : {recalls[2]:.4f}")
    print(f"Thoi gian         : {training_seconds:.2f} giay")

    # ========================================================
    # 6. CLASSIFICATION REPORT
    # ========================================================

    report = classification_report(
        y_val,
        y_pred,
        labels=LABELS,
        target_names=[
            "Khong ngap",
            "Ngap nhe",
            "Ngap nang",
        ],
        zero_division=0,
    )

    (REPORT_DIR / f"{model_name}_classification_report.txt").write_text(
        report,
        encoding="utf-8",
    )

    print("\n", report)

    # ========================================================
    # 7. CONFUSION MATRIX
    # ========================================================

    cm = confusion_matrix(
        y_val,
        y_pred,
        labels=LABELS,
    )

    pd.DataFrame(
        cm,
        index=["actual_0", "actual_1", "actual_2"],
        columns=["pred_0", "pred_1", "pred_2"],
    ).to_csv(
        REPORT_DIR / f"{model_name}_confusion_matrix.csv",
        encoding="utf-8-sig",
    )

    fig, ax = plt.subplots(figsize=(7, 6))

    display = ConfusionMatrixDisplay(
        confusion_matrix=cm,
        display_labels=["Khong ngap", "Ngap nhe", "Ngap nang"],
    )

    display.plot(
        ax=ax,
        cmap="Blues",
        values_format="d",
        colorbar=False,
    )

    ax.set_title(f"Confusion Matrix - {model_name} - V2")

    plt.tight_layout()

    fig.savefig(
        CHART_DIR / f"{model_name}_confusion_matrix.png",
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(fig)

    # ========================================================
    # 8. FEATURE IMPORTANCE
    # ========================================================

    importance = pd.DataFrame({
        "feature": FEATURES,
        "importance": model.feature_importances_,
    })

    importance.to_csv(
        REPORT_DIR / f"{model_name}_feature_importance.csv",
        index=False,
        encoding="utf-8-sig",
    )

    # ========================================================
    # 9. LUU MO HINH RIENG
    # ========================================================

    model_path = MODEL_DIR / f"{model_name}_3class_float64.joblib"

    joblib.dump(model, model_path, compress=3)

    print("Da luu:", model_path)

    del model, y_pred
    gc.collect()

# ============================================================
# 10. BANG SO SANH V2
# ============================================================

v2 = pd.DataFrame(results).sort_values(
    "f1_macro",
    ascending=False,
).reset_index(drop=True)

v2_path = REPORT_DIR / "model_comparison_validation_v2.csv"

v2.to_csv(
    v2_path,
    index=False,
    encoding="utf-8-sig",
)

print("\n" + "=" * 70)
print("KET QUA V2 - FLOAT64")
print("=" * 70)

print(
    v2[
        [
            "model",
            "accuracy",
            "balanced_accuracy",
            "f1_macro",
            "recall_label_2",
            "training_seconds",
        ]
    ].to_string(
        index=False,
        float_format=lambda v: f"{v:.4f}",
    )
)

# ============================================================
# 11. DOI CHIEU V1 VA V2
# ============================================================

if OLD_REPORT.exists():

    v1 = pd.read_csv(OLD_REPORT)

    comparison = v1[
        [
            "model",
            "accuracy",
            "balanced_accuracy",
            "f1_macro",
            "recall_label_2",
        ]
    ].merge(
        v2[
            [
                "model",
                "accuracy",
                "balanced_accuracy",
                "f1_macro",
                "recall_label_2",
            ]
        ],
        on="model",
        suffixes=("_v1", "_v2"),
    )

    for metric in [
        "accuracy",
        "balanced_accuracy",
        "f1_macro",
        "recall_label_2",
    ]:

        comparison[f"delta_{metric}"] = (
            comparison[f"{metric}_v2"]
            - comparison[f"{metric}_v1"]
        )

    comparison.to_csv(
        REPORT_DIR / "comparison_v1_vs_v2.csv",
        index=False,
        encoding="utf-8-sig",
    )

    print("\n" + "=" * 70)
    print("SO SANH V1 VA V2")
    print("=" * 70)

    print(
        comparison[
            [
                "model",
                "f1_macro_v1",
                "f1_macro_v2",
                "delta_f1_macro",
                "recall_label_2_v1",
                "recall_label_2_v2",
            ]
        ].to_string(
            index=False,
            float_format=lambda v: f"{v:.4f}",
        )
    )

else:
    print("\nKhong tim thay bao cao V1 de doi chieu.")

# ============================================================
# 12. BIEU DO SO SANH
# ============================================================

metrics = [
    "accuracy",
    "balanced_accuracy",
    "f1_macro",
    "recall_label_2",
]

labels = [
    "Accuracy",
    "Balanced Accuracy",
    "Macro F1",
    "Recall nhan 2",
]

x = np.arange(len(v2))
width = 0.19

fig, ax = plt.subplots(figsize=(11, 6))

for i, metric in enumerate(metrics):

    positions = x + (i - 1.5) * width

    ax.bar(
        positions,
        v2[metric],
        width,
        label=labels[i],
    )

ax.set_xticks(x)
ax.set_xticklabels(v2["model"])
ax.set_ylim(0, 1.05)
ax.set_ylabel("Gia tri metric")
ax.set_title("So sanh mo hinh V2 - Float64 - Validation")
ax.legend()
ax.grid(axis="y", alpha=0.2)

plt.tight_layout()

fig.savefig(
    CHART_DIR / "model_comparison_validation_v2.png",
    dpi=300,
    bbox_inches="tight",
)

plt.close(fig)

# ============================================================
# 13. LUU THONG TIN THI NGHIEM
# ============================================================

metadata = {
    "project": "FloodCanTho",
    "experiment": "3class_float64_v2",
    "features": FEATURES,
    "target": TARGET,
    "input_dtype": "float64",
    "train_rows": len(X_train),
    "validation_rows": len(X_val),
    "test_used": False,
    "random_state": SEED,
    "n_estimators": N_ESTIMATORS,
    "max_depth": MAX_DEPTH,
    "min_samples_leaf": MIN_SAMPLES_LEAF,
    "n_jobs": N_JOBS,
    "selection_metric": "f1_macro",
    "best_model": v2.iloc[0]["model"],
}

(REPORT_DIR / "experiment_metadata.json").write_text(
    json.dumps(metadata, indent=2, ensure_ascii=False),
    encoding="utf-8",
)

print("\n" + "=" * 70)
print("HOAN THANH THI NGHIEM V2")
print("=" * 70)

print("Mo hinh dung dau:", v2.iloc[0]["model"])
print("Macro F1:", f"{v2.iloc[0]['f1_macro']:.4f}")
print("Thu muc:", OUTPUT_DIR)
print("TEST CHUA DUOC SU DUNG.")
print("KHONG GHI DE MO HINH WEBSITE.")
