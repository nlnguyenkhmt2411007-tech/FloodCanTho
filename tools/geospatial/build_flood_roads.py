from pathlib import Path
import json
import math

import geopandas as gpd
import rasterio
from shapely.geometry import LineString, mapping
from shapely.ops import transform
from pyproj import Transformer

from config.paths import ROOT

ROADS_FILE = ROOT / "data/processed/roads_raster_area.geojson"
RASTER_FILE = ROOT / "data/raw/100years.tif"
OUTPUT_FILE = ROOT / "data/processed/flood_roads_100years.geojson"

SEGMENT_LENGTH_M = 12
GREEN_MAX = 0.05
RED_MIN = 0.30

features = []
counts = {"green": 0, "yellow": 0, "red": 0, "nodata": 0}

roads = gpd.read_file(ROADS_FILE).to_crs("EPSG:4326")

with rasterio.open(RASTER_FILE) as src:
    to_wgs84 = Transformer.from_crs(
        src.crs, "EPSG:4326", always_xy=True
    ).transform

    roads_projected = roads.to_crs(src.crs)

    for _, road in roads_projected.iterrows():
        geometry = road.geometry

        if geometry is None or geometry.is_empty:
            continue

        if geometry.geom_type == "MultiLineString":
            lines = list(geometry.geoms)
        elif geometry.geom_type == "LineString":
            lines = [geometry]
        else:
            continue

        name = road.get("name")
        if not isinstance(name, str):
            name = "Chua co ten duong"

        for line in lines:
            if line.length <= 0:
                continue

            n = max(1, math.ceil(line.length / SEGMENT_LENGTH_M))

            for i in range(n):
                start = line.length * i / n
                end = line.length * (i + 1) / n
                middle = line.interpolate((start + end) / 2)

                sample = next(
                    src.sample([(middle.x, middle.y)], masked=True)
                )
                value = sample[0]

                if bool(getattr(value, "mask", False)):
                    counts["nodata"] += 1
                    continue

                depth = float(value)

                if not math.isfinite(depth) or depth < 0:
                    counts["nodata"] += 1
                    continue

                if depth < GREEN_MAX:
                    level = "green"
                elif depth < RED_MIN:
                    level = "yellow"
                else:
                    level = "red"

                distances = [start]
                distance = start + 3

                while distance < end:
                    distances.append(distance)
                    distance += 3

                distances.append(end)

                coords = [
                    line.interpolate(d).coords[0]
                    for d in distances
                ]

                segment = LineString(coords)
                segment_wgs84 = transform(to_wgs84, segment)
                point_wgs84 = transform(to_wgs84, middle)

                features.append({
                    "type": "Feature",
                    "geometry": mapping(segment_wgs84),
                    "properties": {
                        "road_name": name,
                        "depth_m": round(depth, 3),
                        "level": level,
                        "longitude": round(point_wgs84.x, 7),
                        "latitude": round(point_wgs84.y, 7),
                        "return_period_years": 100,
                        "data_source": "simulated_raster",
                    },
                })

                counts[level] += 1

OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
    json.dump({
        "type": "FeatureCollection",
        "features": features,
    }, f, ensure_ascii=False)

print("DA TAO FILE:", OUTPUT_FILE)
print("TONG DOAN CO DU LIEU:", len(features))
print("XANH:", counts["green"])
print("VANG:", counts["yellow"])
print("DO:", counts["red"])
print("KHONG CO DU LIEU:", counts["nodata"])
