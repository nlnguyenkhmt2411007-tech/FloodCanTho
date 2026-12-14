
from pathlib import Path
import json

import joblib
import numpy as np
import pandas as pd

from sklearn.metrics import (
    confusion_matrix,
    precision_score,
    recall_score,
    f1_score,
    balanced_accuracy_score,
    accuracy_score,
    roc_auc_score,
)

from config.paths import ROOT

MODEL_FILE = (
    ROOT / "models" / "hist_gradient_boosting_v3.joblib"
)

TEST_FILE = (
    ROOT / "data" / "processed" / "test_dataset_v2.csv"
)

OUTPUT_FILE = (
    ROOT / "data" / "processed" / "classifier_v3_test_results.json"
)

PREDICTION_FILE = (
    ROOT / "data" / "processed" / "classifier_v3_test_predictions.csv"
)

PROBABILITY_THRESHOLD = 0.50


def main():
    print("\n=== DANH GIA MACHINE LEARNING V3 ===")

    if not MODEL_FILE.is_file():
        raise FileNotFoundError(
            f"Khong tim thay mo hinh: {MODEL_FILE}"
        )

    if not TEST_FILE.is_file():
        raise FileNotFoundError(
            f"Khong tim thay du lieu test: {TEST_FILE}"
        )

    print("\nDang tai mo hinh...")
    # Chi tai file joblib do chinh ban tao va tin cay.
    bundle = joblib.load(MODEL_FILE)

    if not isinstance(bundle, dict):
        raise ValueError(
            "File mo hinh khong dung cau truc mong doi."
        )

    model = bundle["model"]
    features = bundle["features"]
    depth_threshold = float(
        bundle["depth_threshold_m"]
    )

    print("Thuat toan:", type(model).__name__)
    print("Dac trung dau vao:", features)
    print("Nguong do sau:", depth_threshold, "m")

    print("\nDang doc tap test...")
    test = pd.read_csv(TEST_FILE)

    required_columns = list(features) + ["depth_m"]

    missing_columns = [
        column
        for column in required_columns
        if column not in test.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Thieu cot: {missing_columns}"
        )

    if test[required_columns].isna().any().any():
        raise ValueError(
            "Tap test co gia tri thieu."
        )

    X_test = test[features]

    y_test = (
        test["depth_m"] >= depth_threshold
    ).astype(int)

    print("So mau test:", len(test))
    print("So mau ngap:", int(y_test.sum()))
    print(
        "So mau khong ngap:",
        int((y_test == 0).sum())
    )

    print("\nDang du doan...")
    probabilities = model.predict_proba(X_test)[:, 1]

    predictions = (
        probabilities >= PROBABILITY_THRESHOLD
    ).astype(int)

    tn, fp, fn, tp = confusion_matrix(
        y_test,
        predictions,
        labels=[0, 1]
    ).ravel()

    metrics = {
        "model": MODEL_FILE.name,
        "test_dataset": TEST_FILE.name,
        "features": list(features),
        "depth_threshold_m": depth_threshold,
        "probability_threshold": PROBABILITY_THRESHOLD,
        "test_samples": int(len(test)),
        "positive_samples": int(y_test.sum()),
        "negative_samples": int((y_test == 0).sum()),
        "confusion_matrix": {
            "TN": int(tn),
            "FP": int(fp),
            "FN": int(fn),
            "TP": int(tp),
        },
        "accuracy": float(
            accuracy_score(y_test, predictions)
        ),
        "precision": float(
            precision_score(
                y_test, predictions, zero_division=0
            )
        ),
        "recall": float(
            recall_score(
                y_test, predictions, zero_division=0
            )
        ),
        "f1_score": float(
            f1_score(
                y_test, predictions, zero_division=0
            )
        ),
        "balanced_accuracy": float(
            balanced_accuracy_score(
                y_test, predictions
            )
        ),
        "roc_auc": (
            float(roc_auc_score(y_test, probabilities))
            if y_test.nunique() == 2
            else None
        ),
    }

    print("\n=== CONFUSION MATRIX ===")
    print("TN:", tn)
    print("FP:", fp)
    print("FN:", fn)
    print("TP:", tp)

    print("\n=== KET QUA DANH GIA ===")

    for key in [
        "accuracy",
        "precision",
        "recall",
        "f1_score",
        "balanced_accuracy",
        "roc_auc",
    ]:
        value = metrics[key]

        if value is None:
            print(f"{key}: N/A")
        else:
            print(f"{key}: {value:.4f}")

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            metrics,
            file,
            ensure_ascii=False,
            indent=2
        )

    result = test.copy()

    result["actual_class"] = y_test.to_numpy()
    result["ml_probability"] = probabilities
    result["ml_prediction"] = predictions
    result["prediction_correct"] = (
        predictions == y_test.to_numpy()
    )

    result.to_csv(
        PREDICTION_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nDa luu bao cao:")
    print(OUTPUT_FILE)

    print("\nDa luu du doan:")
    print(PREDICTION_FILE)

    print("\nHOAN THANH DANH GIA V3")


if __name__ == "__main__":
    main()
