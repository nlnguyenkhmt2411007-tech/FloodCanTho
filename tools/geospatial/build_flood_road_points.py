from pathlib import Path
import json

from config.paths import ROOT

SOURCE = ROOT / "data/processed/flood_roads_100years.geojson"
OUTPUT = ROOT / "frontend/public/data/flood_road_points_100years.geojson"

with SOURCE.open("r", encoding="utf-8") as f:
    data = json.load(f)

features = []

for feature in data["features"]:
    p = feature.get("properties", {})

    lat = p.get("latitude")
    lng = p.get("longitude")
    depth = p.get("depth_m")
    level = p.get("level")

    if lat is None or lng is None or depth is None:
        continue

    features.append({
        "type": "Feature",
        "geometry": {
            "type": "Point",
            "coordinates": [lng, lat]
        },
        "properties": {
            "road_name": p.get("road_name", "Chưa có tên đường"),
            "depth_m": depth,
            "level": level,
            "return_period_years": 100,
            "data_source": "simulated_raster"
        }
    })

OUTPUT.parent.mkdir(parents=True, exist_ok=True)

with OUTPUT.open("w", encoding="utf-8") as f:
    json.dump({
        "type": "FeatureCollection",
        "features": features
    }, f, ensure_ascii=False)

print("DA TAO:", OUTPUT)
print("TONG SO DIEM:", len(features))
print("DUNG LUONG MB:", round(OUTPUT.stat().st_size / 1024 / 1024, 2))
