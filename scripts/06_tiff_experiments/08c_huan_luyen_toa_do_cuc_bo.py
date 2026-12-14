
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
OUTPUT_DIR = ROOT / "results_tiff" / "ml_experiments_v3"

MODEL_DIR = OUTPUT_DIR / "models"
REPORT_DIR = OUTPUT_DIR / "reports"
CHART_DIR = OUTPUT_DIR / "charts"

for folder in [MODEL_DIR, REPORT_DIR, CHART_DIR]:
    folder.mkdir(parents=True, exist_ok=True)

V1_REPORT = (
    ROOT / "results_tiff" / "ml_experiments_v1"
    / "reports" / "model_comparison_validation.csv"
)

V2_REPORT = (
    ROOT / "results_tiff" / "ml_experiments_v2"
    / "reports" / "model_comparison_validation_v2.csv"
)

FEATURES = [
    "x_3857",
    "y_3857",
    "return_period_years",
]

LOCAL_FEATURES = [
    "x_local",
    "y_local",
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
print("FLOODCANTHO - THI NGHIEM V3 - TOA DO CUC BO")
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

    if df[FEATURES + [TARGET]].isna().any().any():
        raise ValueError(f"Co NaN trong {filename}")

    if not np.isfinite(
        df[FEATURES].to_numpy(dtype=np.float64)
    ).all():
        raise ValueError(f"Co Inf trong {filename}")

    if not df[TARGET].isin(LABELS).all():
        raise ValueError(f"Nhan khong hop le: {filename}")

    return df


train_df = load_data("train_sample.csv")
val_df = load_data("validation_sample.csv")

print(f"Train: {len(train_df):,}")
print(f"Validation: {len(val_df):,}")
print("TEST KHONG DUOC SU DUNG")

# ============================================================
# 3. XAC DINH GOC TOA DO TU TRAIN
# ============================================================

x0 = float(train_df["x_3857"].min())
y0 = float(train_df["y_3857"].min())

print("\nGOC TOA DO CUC BO")
print(f"x0 = {x0:.12f}")
print(f"y0 = {y0:.12f}")

# Tru goc trong float64, sau do moi chuyen float32.
# Giu nguyen thu tu feature:
# x_local, y_local, return_period_years.

def make_local_features(df, origin_x, origin_y):
    x_local = (
        df["x_3857"].to_numpy(dtype=np.float64)
        - origin_x
    )

    y_local = (
        df["y_3857"].to_numpy(dtype=np.float64)
        - origin_y
    )

    period = df[
        "return_period_years"
    ].to_numpy(dtype=np.float64)

    X = np.column_stack([
        x_local,
        y_local,
        period,
    ]).astype(np.float32)

    return X


X_train = make_local_features(train_df, x0, y0)
X_val = make_local_features(val_df, x0, y0)

y_train = train_df[TARGET].to_numpy(dtype=np.int8)
y_val = val_df[TARGET].to_numpy(dtype=np.int8)

print("\nKieu du lieu X:", X_train.dtype)
print("So chieu feature:", X_train.shape[1])

# ============================================================
# 4. KIEM TRA SAI SO TOA DO SAU CHUYEN DOI
# ============================================================

original_local = np.column_stack([
    train_df["x_3857"].to_numpy(dtype=np.float64) - x0,
    train_df["y_3857"].to_numpy(dtype=np.float64) - y0,
])

restored_local = (
    X_train[:, :2].astype(np.float64)
)

errors = np.abs(
    original_local - restored_local
)

print("\nKIEM TRA DO CHINH XAC TOA DO CUC BO")
print(
    "Sai so X lon nhat:",
    float(errors[:, 0].max())
)
print(
    "Sai so Y lon nhat:",
    float(errors[:, 1].max())
)

# ============================================================
# 5. LUU THONG TIN TIEN XU LY
# ============================================================

preprocessing = {
    "coordinate_system": "EPSG:3857",
    "coordinate_transformation": "local_origin_subtraction",
    "origin_x": x0,
    "origin_y": y0,
    "input_features": FEATURES,
    "model_features": LOCAL_FEATURES,
    "model_input_dtype": "float32",
    "subtract_origin_before_cast": True,
}

preprocessing_path = (
    MODEL_DIR / "coordinate_preprocessing.json"
)

preprocessing_path.write_text(
    json.dumps(
        preprocessing,
        indent=2,
        ensure_ascii=False,
    ),
    encoding="utf-8",
)

del train_df, val_df
gc.collect()

# ============================================================
# 6. KHOI TAO MO HINH
# ============================================================

def build_model(name):

    common = {
        "max_depth": MAX_DEPTH,
        "min_samples_leaf": MIN_SAMPLES_LEAF,
        "random_state": SEED,
    }

    if name == "decision_tree":
        return DecisionTreeClassifier(**common)

    if name == "random_forest":
        return RandomForestClassifier(
            n_estimators=N_ESTIMATORS,
            n_jobs=N_JOBS,
            **common,
        )

    if name == "extra_trees":
        return ExtraTreesClassifier(
            n_estimators=N_ESTIMATORS,
            n_jobs=N_JOBS,
            **common,
        )

    raise ValueError(name)


results = []

# ============================================================
# 7. HUAN LUYEN BA MO HINH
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
    # 8. DANH GIA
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

    recall_per_class = recall_score(
        y_val, y_pred,
        labels=LABELS,
        average=None,
        zero_division=0,
    )

    precision_per_class = precision_score(
        y_val, y_pred,
        labels=LABELS,
        average=None,
        zero_division=0,
    )

    f1_per_class = f1_score(
        y_val, y_pred,
        labels=LABELS,
        average=None,
        zero_division=0,
    )

    results.append({
        "model": model_name,
        "accuracy": accuracy,
        "balanced_accuracy": balanced_accuracy,
        "precision_macro": precision_macro,
        "recall_macro": recall_macro,
        "f1_macro": f1_macro,
        "f1_weighted": f1_weighted,
        "precision_label_2": float(precision_per_class[2]),
        "recall_label_0": float(recall_per_class[0]),
        "recall_label_1": float(recall_per_class[1]),
        "recall_label_2": float(recall_per_class[2]),
        "f1_label_2": float(f1_per_class[2]),
        "training_seconds": training_seconds,
    })

    print(f"Accuracy          : {accuracy:.4f}")
    print(f"Balanced Accuracy : {balanced_accuracy:.4f}")
    print(f"Macro F1          : {f1_macro:.4f}")
    print(f"Weighted F1       : {f1_weighted:.4f}")
    print(
        f"Precision nhan 2  : {precision_per_class[2]:.4f}"
    )
    print(
        f"Recall nhan 2     : {recall_per_class[2]:.4f}"
    )
    print(
        f"F1 nhan 2         : {f1_per_class[2]:.4f}"
    )
    print(
        f"Thoi gian         : {training_seconds:.2f} giay"
    )

    # ========================================================
    # 9. CLASSIFICATION REPORT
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

    print("\n", report)

    # ========================================================
    # 10. CONFUSION MATRIX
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
        f"Confusion Matrix - {model_name} - V3"
    )

    plt.tight_layout()

    fig.savefig(
        CHART_DIR / f"{model_name}_confusion_matrix.png",
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(fig)

    # ========================================================
    # 11. FEATURE IMPORTANCE
    # ========================================================

    importance = pd.DataFrame({
        "feature": LOCAL_FEATURES,
        "importance": model.feature_importances_,
    })

    importance.to_csv(
        REPORT_DIR / f"{model_name}_feature_importance.csv",
        index=False,
        encoding="utf-8-sig",
    )

    # ========================================================
    # 12. LUU MO HINH
    # ========================================================

    model_path = (
        MODEL_DIR
        / f"{model_name}_3class_local.joblib"
    )

    joblib.dump(
        model,
        model_path,
        compress=3,
    )

    print("Da luu mo hinh:", model_path)

    del model, y_pred
    gc.collect()

# ============================================================
# 13. BANG KET QUA V3
# ============================================================

v3 = pd.DataFrame(results).sort_values(
    "f1_macro",
    ascending=False,
).reset_index(drop=True)

v3_path = (
    REPORT_DIR / "model_comparison_validation_v3.csv"
)

v3.to_csv(
    v3_path,
    index=False,
    encoding="utf-8-sig",
)

print("\n" + "=" * 70)
print("KET QUA V3 - TOA DO CUC BO")
print("=" * 70)

print(
    v3[
        [
            "model",
            "accuracy",
            "balanced_accuracy",
            "f1_macro",
            "precision_label_2",
            "recall_label_2",
            "f1_label_2",
            "training_seconds",
        ]
    ].to_string(
        index=False,
        float_format=lambda v: f"{v:.4f}",
    )
)

# ============================================================
# 14. SO SANH V1, V2, V3
# ============================================================

comparison = v3[
    ["model", "accuracy", "f1_macro", "recall_label_2"]
].rename(
    columns={
        "accuracy": "accuracy_v3",
        "f1_macro": "f1_macro_v3",
        "recall_label_2": "recall_label_2_v3",
    }
)

for version, path in [
    ("v1", V1_REPORT),
    ("v2", V2_REPORT),
]:

    if not path.exists():
        print(f"Khong tim thay bao cao {version}: {path}")
        continue

    old = pd.read_csv(path)

    old = old[
        ["model", "accuracy", "f1_macro", "recall_label_2"]
    ].rename(
        columns={
            "accuracy": f"accuracy_{version}",
            "f1_macro": f"f1_macro_{version}",
            "recall_label_2": f"recall_label_2_{version}",
        }
    )

    comparison = comparison.merge(
        old,
        on="model",
        how="left",
    )

comparison_path = (
    REPORT_DIR / "comparison_v1_v2_v3.csv"
)

comparison.to_csv(
    comparison_path,
    index=False,
    encoding="utf-8-sig",
)

print("\n" + "=" * 70)
print("SO SANH V1 - V2 - V3")
print("=" * 70)

print(
    comparison.to_string(
        index=False,
        float_format=lambda v: f"{v:.4f}",
    )
)

# ============================================================
# 15. BIEU DO SO SANH
# ============================================================

metrics = [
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

x = np.arange(len(v3))
width = 0.19

fig, ax = plt.subplots(figsize=(11, 6))

for i, metric in enumerate(metrics):

    positions = x + (i - 1.5) * width

    ax.bar(
        positions,
        v3[metric],
        width,
        label=metric_labels[i],
    )

ax.set_xticks(x)
ax.set_xticklabels(v3["model"])
ax.set_ylim(0, 1.05)
ax.set_ylabel("Gia tri metric")
ax.set_title(
    "So sanh 3 thuat toan - V3 - Validation"
)
ax.legend()
ax.grid(axis="y", alpha=0.2)

plt.tight_layout()

fig.savefig(
    CHART_DIR / "model_comparison_validation_v3.png",
    dpi=300,
    bbox_inches="tight",
)

plt.close(fig)

# ============================================================
# 16. LUU METADATA
# ============================================================

metadata = {
    "project": "FloodCanTho",
    "experiment": "3class_local_coordinates_v3",
    "features": LOCAL_FEATURES,
    "target": TARGET,
    "coordinate_origin": {
        "x0": x0,
        "y0": y0,
    },
    "coordinate_system": "EPSG:3857",
    "model_input_dtype": "float32",
    "train_rows": len(X_train),
    "validation_rows": len(X_val),
    "test_used": False,
    "random_state": SEED,
    "n_estimators": N_ESTIMATORS,
    "max_depth": MAX_DEPTH,
    "min_samples_leaf": MIN_SAMPLES_LEAF,
    "n_jobs": N_JOBS,
    "selection_metric": "f1_macro",
    "best_model_on_validation": v3.iloc[0]["model"],
}

(
    REPORT_DIR / "experiment_metadata.json"
).write_text(
    json.dumps(
        metadata,
        indent=2,
        ensure_ascii=False,
    ),
    encoding="utf-8",
)

print("\n" + "=" * 70)
print("HOAN THANH THI NGHIEM V3")
print("=" * 70)

print("Mo hinh dung dau:", v3.iloc[0]["model"])
print(
    "Macro F1:",
    f"{v3.iloc[0]['f1_macro']:.4f}",
)
print("Ket qua:", OUTPUT_DIR)
print("TEST CHUA DUOC SU DUNG.")
print("KHONG GHI DE MO HINH WEBSITE.")
