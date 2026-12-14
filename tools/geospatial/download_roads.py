
from pathlib import Path
import osmnx as ox

from config.paths import ROOT
OUTPUT = ROOT / "data" / "processed" / "roads_raster_area.geojson"
OUTPUT.parent.mkdir(parents=True, exist_ok=True)

# Pham vi raster 100years.tif (WGS84)
WEST = 105.737369
SOUTH = 10.032220
EAST = 105.763636
NORTH = 10.060782

# OSMnx 2.x nhan bbox theo thu tu:
# (west, south, east, north)
bbox = (WEST, SOUTH, EAST, NORTH)

print("Dang tai duong giao thong trong vung raster...")

graph = ox.graph_from_bbox(
    bbox=bbox,
    network_type="drive",
    simplify=True,
)

edges = ox.graph_to_gdfs(graph, nodes=False, edges=True)
edges = edges.reset_index()

columns = [
    c for c in ["name", "highway", "geometry"]
    if c in edges.columns
]

roads = edges[columns].copy()
roads = roads.to_crs("EPSG:4326")

# Chi giu cac doan duong giao voi raster
from shapely.geometry import box

raster_area = box(WEST, SOUTH, EAST, NORTH)
roads["geometry"] = roads.geometry.intersection(raster_area)
roads = roads[~roads.geometry.is_empty].copy()

roads.to_file(OUTPUT, driver="GeoJSON")

print("DA LUU:", OUTPUT)

print("SO DOAN DUONG:", len(roads))
print("GIOI HAN:", roads.total_bounds)
