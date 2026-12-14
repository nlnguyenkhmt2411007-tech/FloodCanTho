import csv
import json
import time
import urllib.request
from pathlib import Path
from datetime import datetime

BASE_URL = "http://127.0.0.1:8000"
PERIODS = [2, 5, 10, 20, 50, 100]
THRESHOLD = 0.30

# Luoi diem nam trong khung nghien cuu hien tai.
# Day la cac diem kiem thu, khong phai diem quan trac.
LAT_MIN, LAT_MAX = 10.034, 10.059
LON_MIN, LON_MAX = 105.739, 105.762
GRID_SIZE = 5

from config.paths import REPORT_DIR
OUTPUT_DIR = REPORT_DIR / "ml_evaluation"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def api_post(endpoint, payload):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        BASE_URL + endpoint,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))

def get_number(value):
    try:
        return float(value) if value is not None else None
    except (ValueError, TypeError):
        return None

def grid_values(start, end, count):
    return [
        round(start + (end - start) * i / (count - 1), 8)
        for i in range(count)
    ]

rows = []
latitudes = grid_values(LAT_MIN, LAT_MAX, GRID_SIZE)
longitudes = grid_values(LON_MIN, LON_MAX, GRID_SIZE)

total = GRID_SIZE * GRID_SIZE * len(PERIODS)
index = 0

for lat in latitudes:
    for lon in longitudes:
        for period in PERIODS:
            index += 1
            payload = {
                "latitude": lat,
                "longitude": lon,
                "return_period_years": period,
            }

            row = {
                "latitude": lat,
                "longitude": lon,
                "return_period_years": period,
                "ml_probability": None,
                "ml_prediction": None,
                "raster_depth_m": None,
                "raster_class": None,
                "agreement": None,
                "status": "error",
                "error": "",
            }

            try:
                ml = api_post("/api/ml-predict", payload)
                raster = api_post("/api/predict", payload)

                probability = get_number(ml.get("ml_probability"))
                prediction = ml.get("ml_prediction")
                depth = get_number(raster.get("depth_m"))

                if (
                    probability is None
                    or prediction not in (0, 1)
                    or depth is None
                ):
                    row["status"] = "missing_data"
                else:
                    raster_class = int(depth >= THRESHOLD)
                    row.update({
                        "ml_probability": probability,
                        "ml_prediction": prediction,
                        "raster_depth_m": depth,
                        "raster_class": raster_class,
                        "agreement": int(prediction == raster_class),
                        "status": "success",
                    })

            except Exception as exc:
                row["error"] = str(exc)[:300]

            rows.append(row)
            print(
                f"[{index}/{total}] "
                f"lat={lat} lon={lon} "
                f"period={period}: {row['status']}",
                flush=True,
            )

            time.sleep(0.05)

csv_path = OUTPUT_DIR / "ml_grid_results.csv"
fields = [
    "latitude",
    "longitude",
    "return_period_years",
    "ml_probability",
    "ml_prediction",
    "raster_depth_m",
    "raster_class",
    "agreement",
    "status",
    "error",
]

with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

valid = [r for r in rows if r["status"] == "success"]
correct = sum(r["agreement"] for r in valid)
positives = sum(r["raster_class"] for r in valid)

summary = {
    "created_at": datetime.now().isoformat(),
    "data_source": "simulated_raster_and_random_forest_v2",
    "is_real_world_validation": False,
    "total_cases": len(rows),
    "valid_cases": len(valid),
    "failed_or_missing_cases": len(rows) - len(valid),
    "agreement_cases": correct,
    "agreement_rate": (
        round(correct / len(valid), 4) if valid else None
    ),
    "raster_positive_cases": positives,
    "raster_negative_cases": len(valid) - positives,
    "threshold_m": THRESHOLD,
}

summary_path = OUTPUT_DIR / "ml_grid_summary.json"
summary_path.write_text(
    json.dumps(summary, ensure_ascii=False, indent=2),
    encoding="utf-8",
)

print("\n===== KET QUA =====")
print(json.dumps(summary, ensure_ascii=False, indent=2))
print("\nCSV:", csv_path)
print("JSON:", summary_path)
