
from pathlib import Path
import json
import time
import gc

import numpy as np
import pandas as pd
import joblib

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

INPUT_DIR = (
    ROOT / "results_tiff" / "ml_training_ready"
)

OUTPUT_DIR = (
    ROOT / "results_tiff" / "ml_experiments_v1"
)

MODEL_DIR = OUTPUT_DIR / "models"
CHART_DIR = OUTPUT_DIR / "charts"
REPORT_DIR = OUTPUT_DIR / "reports"

for folder in [MODEL_DIR, CHART_DIR, REPORT_DIR]:
    folder.mkdir(parents=True, exist_ok=True)

TRAIN_PATH = INPUT_DIR / "train_sample.csv"
VAL_PATH = INPUT_DIR / "validation_sample.csv"

FEATURES = [
    "x_3857",
    "y_3857",
    "return_period_years",
]

TARGET = "flood_label"
LABELS = [0, 1, 2]

RANDOM_STATE = 42

# Gioi han so luong luong CPU cho may RAM 12GB
N_JOBS = 4

# Cau hinh cay de kiem soat bo nho
MAX_DEPTH = 20
MIN_SAMPLES_LEAF = 5
N_ESTIMATORS = 100

# ============================================================
# 2. DOC DU LIEU
# ============================================================

print("=" * 70)
print("HUAN LUYEN VA SO SANH MO HINH - FLOODCANTHO")
print("=" * 70)

for path in [TRAIN_PATH, VAL_PATH]:
    if not path.exists():
        raise FileNotFoundError(
            f"Khong tim thay: {path}"
        )

USECOLS = FEATURES + [TARGET]

DTYPES = {
    "x_3857": "float64",
    "y_3857": "float64",
    "return_period_years": "int16",
    "flood_label": "int8",
}

train_df = pd.read_csv(
    TRAIN_PATH,
    usecols=USECOLS,
    dtype=DTYPES,
)

val_df = pd.read_csv(
    VAL_PATH,
    usecols=USECOLS,
    dtype=DTYPES,
)

print(f"\nTrain: {len(train_df):,} ban ghi")
print(f"Validation: {len(val_df):,} ban ghi")

# ============================================================
# 3. KIEM TRA DU LIEU
# ============================================================

for name, df in [
    ("Train", train_df),
    ("Validation", val_df),
]:
    if df[USECOLS].isna().any().any():
        raise ValueError(
            f"{name} co gia tri NaN"
        )

    if not np.isfinite(
        df[FEATURES].to_numpy()
    ).all():
        raise ValueError(
            f"{name} co gia tri Inf"
        )

    invalid_labels = set(
        df[TARGET].unique()
    ) - set(LABELS)

    if invalid_labels:
        raise ValueError(
            f"{name} co nhan khong hop le: "
            f"{invalid_labels}"
        )

    print(
        f"{name} label counts:",
        df[TARGET].value_counts().sort_index().to_dict()
    )

# ============================================================
# 4. TAO X VA Y
# ============================================================

X_train = train_df[
    FEATURES
].to_numpy(dtype=np.float32)

y_train = train_df[
    TARGET
].to_numpy(dtype=np.int8)

X_val = val_df[
    FEATURES
].to_numpy(dtype=np.float32)

y_val = val_df[
    TARGET
].to_numpy(dtype=np.int8)

del train_df, val_df
gc.collect()

# ============================================================
# 5. KHOI TAO BA MO HINH
# ============================================================

MODELS = {
    "decision_tree": DecisionTreeClassifier(
        max_depth=MAX_DEPTH,
        min_samples_leaf=MIN_SAMPLES_LEAF,
        random_state=RANDOM_STATE,
    ),

    "random_forest": RandomForestClassifier(
        n_estimators=N_ESTIMATORS,
        max_depth=MAX_DEPTH,
        min_samples_leaf=MIN_SAMPLES_LEAF,
        n_jobs=N_JOBS,
        random_state=RANDOM_STATE,
    ),

    "extra_trees": ExtraTreesClassifier(
        n_estimators=N_ESTIMATORS,
        max_depth=MAX_DEPTH,
        min_samples_leaf=MIN_SAMPLES_LEAF,
        n_jobs=N_JOBS,
        random_state=RANDOM_STATE,
    ),
}

results = []

# ============================================================
# 6. HUAN LUYEN VA DANH GIA
# ============================================================

for model_name, model in MODELS.items():

    print("\n" + "-" * 70)
    print("MO HINH:", model_name)
    print("-" * 70)

    start_time = time.perf_counter()

    model.fit(X_train, y_train)

    training_seconds = (
        time.perf_counter() - start_time
    )

    print(
        f"Thoi gian huan luyen: "
        f"{training_seconds:.2f} giay"
    )

    y_pred = model.predict(X_val)

    # ========================================================
    # 7. TINH METRICS
    # ========================================================

    accuracy = accuracy_score(y_val, y_pred)

    balanced_accuracy = balanced_accuracy_score(
        y_val, y_pred
    )

    precision_macro = precision_score(
        y_val,
        y_pred,
        average="macro",
        labels=LABELS,
        zero_division=0,
    )

    recall_macro = recall_score(
        y_val,
        y_pred,
        average="macro",
        labels=LABELS,
        zero_division=0,
    )

    f1_macro = f1_score(
        y_val,
        y_pred,
        average="macro",
        labels=LABELS,
        zero_division=0,
    )

    f1_weighted = f1_score(
        y_val,
        y_pred,
        average="weighted",
        labels=LABELS,
        zero_division=0,
    )

    recall_per_class = recall_score(
        y_val,
        y_pred,
        average=None,
        labels=LABELS,
        zero_division=0,
    )

    recall_label_2 = float(
        recall_per_class[2]
    )

    results.append({
        "model": model_name,
        "accuracy": accuracy,
        "balanced_accuracy": balanced_accuracy,
        "precision_macro": precision_macro,
        "recall_macro": recall_macro,
        "f1_macro": f1_macro,
        "f1_weighted": f1_weighted,
        "recall_label_0": float(recall_per_class[0]),
        "recall_label_1": float(recall_per_class[1]),
        "recall_label_2": recall_label_2,
        "training_seconds": training_seconds,
    })

    print(f"Accuracy          : {accuracy:.4f}")
    print(f"Balanced Accuracy : {balanced_accuracy:.4f}")
    print(f"Precision Macro   : {precision_macro:.4f}")
    print(f"Recall Macro      : {recall_macro:.4f}")
    print(f"F1 Macro          : {f1_macro:.4f}")
    print(f"F1 Weighted       : {f1_weighted:.4f}")
    print(f"Recall nhan 2     : {recall_label_2:.4f}")

    # ========================================================
    # 8. CLASSIFICATION REPORT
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

    report_path = (
        REPORT_DIR
        / f"{model_name}_classification_report.txt"
    )

    report_path.write_text(
        report,
        encoding="utf-8",
    )

    print("\nClassification Report:")
    print(report)

    # ========================================================
    # 9. CONFUSION MATRIX
    # ========================================================

    cm = confusion_matrix(
        y_val,
        y_pred,
        labels=LABELS,
    )

    cm_df = pd.DataFrame(
        cm,
        index=[
            "actual_0",
            "actual_1",
            "actual_2",
        ],
        columns=[
            "pred_0",
            "pred_1",
            "pred_2",
        ],
    )

    cm_df.to_csv(
        REPORT_DIR / f"{model_name}_confusion_matrix.csv",
        encoding="utf-8-sig",
    )

    fig, ax = plt.subplots(
        figsize=(7, 6)
    )

    display = ConfusionMatrixDisplay(
        confusion_matrix=cm,
        display_labels=[
            "Khong ngap",
            "Ngap nhe",
            "Ngap nang",
        ],
    )

    display.plot(
        ax=ax,
        cmap="Blues",
        values_format="d",
        colorbar=False,
    )

    ax.set_title(
        f"Confusion Matrix - {model_name}"
    )

    ax.set_xlabel("Nhan du doan")
    ax.set_ylabel("Nhan thuc te")

    plt.tight_layout()

    plt.savefig(
        CHART_DIR / f"{model_name}_confusion_matrix.png",
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(fig)

    # ========================================================
    # 10. FEATURE IMPORTANCE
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

    fig, ax = plt.subplots(
        figsize=(7, 4)
    )

    ax.barh(
        importance["feature"],
        importance["importance"],
    )

    ax.set_title(
        f"Feature Importance - {model_name}"
    )

    ax.set_xlabel("Muc do quan trong")

    plt.tight_layout()

    plt.savefig(
        CHART_DIR / f"{model_name}_feature_importance.png",
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(fig)

    # ========================================================
    # 11. LUU MO HINH
    # ========================================================

    model_path = (
        MODEL_DIR / f"{model_name}_3class.joblib"
    )

    joblib.dump(
        model,
        model_path,
        compress=3,
    )

    print("\nDa luu mo hinh:", model_path)

    # Giai phong bo nho truoc mo hinh tiep theo
    del model, y_pred
    gc.collect()

# ============================================================
# 12. BANG SO SANH METRICS
# ============================================================

results_df = pd.DataFrame(results)

results_df = results_df.sort_values(
    by="f1_macro",
    ascending=False,
).reset_index(drop=True)

comparison_path = (
    REPORT_DIR / "model_comparison_validation.csv"
)

results_df.to_csv(
    comparison_path,
    index=False,
    encoding="utf-8-sig",
)

print("\n" + "=" * 70)
print("BANG SO SANH MO HINH TREN VALIDATION")
print("=" * 70)

print(
    results_df[
        [
            "model",
            "accuracy",
            "balanced_accuracy",
            "f1_macro",
            "f1_weighted",
            "recall_label_2",
            "training_seconds",
        ]
    ].to_string(
        index=False,
        float_format=lambda x: f"{x:.4f}",
    )
)

# ============================================================
# 13. BIEU DO SO SANH MO HINH
# ============================================================

metric_names = [
    "accuracy",
    "balanced_accuracy",
    "f1_macro",
    "recall_label_2",
]

metric_labels = [
    "Accuracy",
    "Balanced Accuracy",
    "Macro F1",
    "Recall nhan 2",
]

x = np.arange(len(results_df))
width = 0.19

fig, ax = plt.subplots(
    figsize=(11, 6)
)

for i, (metric, label) in enumerate(
    zip(metric_names, metric_labels)
):

    positions = (
        x + (i - 1.5) * width
    )

    ax.bar(
        positions,
        results_df[metric],
        width,
        label=label,
    )

ax.set_xticks(x)
ax.set_xticklabels(
    results_df["model"]
)

ax.set_ylim(0, 1.05)
ax.set_ylabel("Gia tri metric")

ax.set_title(
    "So sanh 3 thuat toan tren tap Validation"
)

ax.legend()
ax.grid(axis="y", alpha=0.2)

plt.tight_layout()

plt.savefig(
    CHART_DIR / "model_comparison_validation.png",
    dpi=300,
    bbox_inches="tight",
)

plt.close(fig)

# ============================================================
# 14. LUU THONG TIN THI NGHIEM
# ============================================================

metadata = {
    "project": "FloodCanTho",
    "experiment": "3_class_spatial_split_v1",
    "features": FEATURES,
    "target": TARGET,
    "labels": LABELS,
    "train_rows": len(X_train),
    "validation_rows": len(X_val),
    "test_used": False,
    "random_state": RANDOM_STATE,
    "n_jobs": N_JOBS,
    "n_estimators": N_ESTIMATORS,
    "max_depth": MAX_DEPTH,
    "min_samples_leaf": MIN_SAMPLES_LEAF,
    "train_sampling": {
        "label_0": 0.50,
        "label_1": 0.30,
        "label_2": 0.20,
    },
    "selection_metric": "f1_macro",
    "best_model_on_validation": (
        results_df.iloc[0]["model"]
    ),
}

metadata_path = (
    REPORT_DIR / "experiment_metadata.json"
)

metadata_path.write_text(
    json.dumps(
        metadata,
        indent=2,
        ensure_ascii=False,
    ),
    encoding="utf-8",
)

print("\n" + "=" * 70)
print("HOAN THANH HUAN LUYEN 3 MO HINH")
print("=" * 70)

print(
    "Mo hinh dung dau Validation:",
    results_df.iloc[0]["model"],
)

print(
    "Macro F1:",
    f"{results_df.iloc[0]['f1_macro']:.4f}",
)

print("\nKet qua:", OUTPUT_DIR)
print("Bang metrics:", comparison_path)
print("Da luu 3 mo hinh vao:", MODEL_DIR)

print(
    "\nCHUA SU DUNG TEST."
    "\nKHONG GHI DE MO HINH CUA WEBSITE."
)
