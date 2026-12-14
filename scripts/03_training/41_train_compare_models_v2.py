from pathlib import Path
import json

import joblib
import pandas as pd

from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import (
    precision_score,
    recall_score,
    f1_score,
    balanced_accuracy_score,
    confusion_matrix,
)

from config.paths import ROOT
DATA_DIR = ROOT / "data" / "processed"
MODEL_DIR = ROOT / "models"
REPORT_DIR = ROOT / "reports"

MODEL_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

FEATURES = [
    "x_3857",
    "y_3857",
    "return_period_years",
]

DEPTH_THRESHOLD = 0.30
PROBABILITY_THRESHOLD = 0.50

print("DANG DOC DU LIEU V2...")

train = pd.read_csv(DATA_DIR / "train_dataset_v2.csv")
validation = pd.read_csv(DATA_DIR / "validation_dataset_v2.csv")
test = pd.read_csv(DATA_DIR / "test_dataset_v2.csv")

X_train = train[FEATURES]
y_train = (train["depth_m"] >= DEPTH_THRESHOLD).astype(int)

X_val = validation[FEATURES]
y_val = (validation["depth_m"] >= DEPTH_THRESHOLD).astype(int)

X_test = test[FEATURES]
y_test = (test["depth_m"] >= DEPTH_THRESHOLD).astype(int)

print("Train:", len(train))
print("Validation:", len(validation))
print("Test:", len(test))

models = {
    "Random Forest v2": {
        "path": MODEL_DIR / "random_forest_classifier_v2.joblib",
        "model": None,
    },
    "Decision Tree": {
        "path": MODEL_DIR / "decision_tree_classifier_v2.joblib",
        "model": DecisionTreeClassifier(
            max_depth=15,
            min_samples_leaf=5,
            class_weight="balanced",
            random_state=42,
        ),
    },
    "Extra Trees": {
        "path": MODEL_DIR / "extra_trees_classifier_v2.joblib",
        "model": ExtraTreesClassifier(
            n_estimators=200,
            max_depth=15,
            min_samples_leaf=5,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        ),
    },
}

results = []

for name, config in models.items():
    print("\n" + "=" * 55)
    print("MO HINH:", name)

    model = config["model"]
    path = config["path"]

    if model is None:
        print("Tai Random Forest v2 hien co...")
        model = joblib.load(path)
    else:
        print("Dang huan luyen...")
        model.fit(X_train, y_train)
        joblib.dump(model, path)
        print("Da luu:", path)

    probabilities = model.predict_proba(X_test)[:, 1]

    predictions = (
        probabilities >= PROBABILITY_THRESHOLD
    ).astype(int)

    tn, fp, fn, tp = confusion_matrix(
        y_test, predictions, labels=[0, 1]
    ).ravel()

    row = {
        "model": name,
        "test_samples": int(len(test)),
        "precision": float(
            precision_score(y_test, predictions, zero_division=0)
        ),
        "recall": float(
            recall_score(y_test, predictions, zero_division=0)
        ),
        "f1_score": float(
            f1_score(y_test, predictions, zero_division=0)
        ),
        "balanced_accuracy": float(
            balanced_accuracy_score(y_test, predictions)
        ),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
    }

    results.append(row)

    print("Precision:", f"{row['precision']:.2%}")
    print("Recall:", f"{row['recall']:.2%}")
    print("F1-score:", f"{row['f1_score']:.2%}")
    print("Balanced accuracy:", f"{row['balanced_accuracy']:.2%}")

report = {
    "description": "So sanh 3 thuat toan ML v2 tren cung tap test",
    "depth_threshold_m": DEPTH_THRESHOLD,
    "probability_threshold": PROBABILITY_THRESHOLD,
    "features": FEATURES,
    "results": results,
}

output = REPORT_DIR / "ml_models_comparison_v2.json"

with open(output, "w", encoding="utf-8") as file:
    json.dump(report, file, indent=2, ensure_ascii=False)

print("\nDA LUU BAO CAO:", output)
print("HOAN THANH SO SANH 3 THUAT TOAN")