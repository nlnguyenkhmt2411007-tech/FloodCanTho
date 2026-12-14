import csv
import json
import random
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

BASE_URL = "http://127.0.0.1:8000"
PERIODS = [2, 5, 10, 20, 50, 100]
THRESHOLD = 0.30
SAMPLES_PER_CLASS = 15
RANDOM_SEED = 42

from config.paths import REPORT_DIR
OUTPUT_DIR = REPORT_DIR / "ml_evaluation_v2"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

random.seed(RANDOM_SEED)


def api_request(endpoint, payload=None):
    if payload is None:
        request = urllib.request.Request(
            BASE_URL + endpoint,
            method="GET",
        )
    else:
        request = urllib.request.Request(
            BASE_URL + endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"HTTP {exc.code}: {detail[:300]}"
        ) from exc


def safe_float(value):
    try:
        result = float(value)
        return result if result == result else None
    except (TypeError, ValueError):
        return None


def calculate_metrics(rows):
    valid = [
        row for row in rows
        if row["status"] == "success"
    ]

    tp = sum(
        1 for row in valid
        if row["raster_class"] == 1
        and row["ml_prediction"] == 1
    )
    tn = sum(
        1 for row in valid
        if row["raster_class"] == 0
        and row["ml_prediction"] == 0
    )
    fp = sum(
        1 for row in valid
        if row["raster_class"] == 0
        and row["ml_prediction"] == 1
    )
    fn = sum(
        1 for row in valid
        if row["raster_class"] == 1
        and row["ml_prediction"] == 0
    )

    total = len(valid)

    accuracy = (tp + tn) / total if total else None
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None

    if precision is not None and recall is not None:
        denominator = precision + recall
        f1 = (
            2 * precision * recall / denominator
            if denominator else 0.0
        )
    else:
        f1 = None

    return {
        "total_valid": total,
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1_score": f1,
        "raster_positive": tp + fn,
        "raster_negative": tn + fp,
    }


all_rows = []
sampling_summary = []

for period in PERIODS:
    print(f"\n===== CHU KY {period} NAM =====", flush=True)

    try:
        # Step nho de tim nhieu diem hon.
        response = api_request(
            f"/api/flood-points?period={period}&step=20"
        )

        points = response.get("points", [])

        positive = []
        negative = []

        for point in points:
            lat = safe_float(point.get("latitude"))
            lon = safe_float(point.get("longitude"))
            depth = safe_float(point.get("depth_m"))

            if lat is None or lon is None or depth is None:
                continue

            record = {
                "latitude": lat,
                "longitude": lon,
                "sampled_depth_m": depth,
            }

            if depth >= THRESHOLD:
                positive.append(record)
            else:
                negative.append(record)

        selected_positive = random.sample(
            positive,
            min(SAMPLES_PER_CLASS, len(positive)),
        )
        selected_negative = random.sample(
            negative,
            min(SAMPLES_PER_CLASS, len(negative)),
        )

        selected = selected_positive + selected_negative
        random.shuffle(selected)

        sampling_summary.append({
            "period": period,
            "available_positive": len(positive),
            "available_negative": len(negative),
            "selected_positive": len(selected_positive),
            "selected_negative": len(selected_negative),
        })

        print(
            f"Tim thay {len(positive)} diem ngap, "
            f"{len(negative)} diem duoi nguong.",
            flush=True,
        )

        for index, point in enumerate(selected, start=1):
            payload = {
                "latitude": point["latitude"],
                "longitude": point["longitude"],
                "return_period_years": period,
            }

            row = {
                **payload,
                "sampled_depth_m": point["sampled_depth_m"],
                "ml_probability": None,
                "ml_prediction": None,
                "raster_depth_m": None,
                "raster_class": None,
                "agreement": None,
                "status": "error",
                "error": "",
            }

            try:
                ml = api_request("/api/ml-predict", payload)
                raster = api_request("/api/predict", payload)

                probability = safe_float(
                    ml.get("ml_probability")
                )
                prediction = ml.get("ml_prediction")
                depth = safe_float(raster.get("depth_m"))

                if (
                    probability is None
                    or type(prediction) is not int
                    or prediction not in (0, 1)
                    or depth is None
                ):
                    row["status"] = "missing_data"
                    row["error"] = (
                        f"ML status={ml.get('status')}; "
                        f"Raster status={raster.get('status')}; "
                        f"ML class={prediction}; depth={depth}"
                    )
                else:
                    raster_class = int(depth >= THRESHOLD)

                    row.update({
                        "ml_probability": probability,
                        "ml_prediction": prediction,
                        "raster_depth_m": depth,
                        "raster_class": raster_class,
                        "agreement": int(
                            prediction == raster_class
                        ),
                        "status": "success",
                    })

            except Exception as exc:
                row["error"] = str(exc)[:500]

            all_rows.append(row)

            print(
                f"[{index}/{len(selected)}] "
                f"period={period}, "
                f"raster={row['raster_class']}, "
                f"ML={row['ml_prediction']}, "
                f"status={row['status']}",
                flush=True,
            )

    except Exception as exc:
        print(
            f"Khong lay duoc diem cho chu ky {period}: {exc}",
            flush=True,
        )
        sampling_summary.append({
            "period": period,
            "error": str(exc),
        })


csv_path = OUTPUT_DIR / "ml_balanced_results.csv"

fields = [
    "latitude",
    "longitude",
    "return_period_years",
    "sampled_depth_m",
    "ml_probability",
    "ml_prediction",
    "raster_depth_m",
    "raster_class",
    "agreement",
    "status",
    "error",
]

with csv_path.open(
    "w", newline="", encoding="utf-8-sig"
) as file:
    writer = csv.DictWriter(file, fieldnames=fields)
    writer.writeheader()
    writer.writerows(all_rows)


metrics = calculate_metrics(all_rows)

summary = {
    "created_at": datetime.now().isoformat(),
    "dataset": "simulated_raster",
    "model": "Random Forest v2",
    "is_real_world_validation": False,
    "threshold_m": THRESHOLD,
    "random_seed": RANDOM_SEED,
    "sampling": sampling_summary,
    "total_selected": len(all_rows),
    "status_counts": dict(
        Counter(row["status"] for row in all_rows)
    ),
    "metrics": metrics,
    "note": (
        "Metrics compare ML against raster-derived labels, "
        "not independent real-world flood observations."
    ),
}

json_path = OUTPUT_DIR / "ml_balanced_summary.json"

json_path.write_text(
    json.dumps(
        summary,
        ensure_ascii=False,
        indent=2,
        allow_nan=False,
    ),
    encoding="utf-8",
)

print("\n========== TONG KET ==========")
print(
    json.dumps(
        summary,
        ensure_ascii=False,
        indent=2,
    )
)
print("\nCSV:", csv_path)
print("JSON:", json_path)
