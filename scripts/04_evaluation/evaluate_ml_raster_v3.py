"""FloodCanTho: independent local raster-vs-ML integration check (not field validation)."""
import csv
import json
import math
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import transform as transform_crs

from config.paths import ROOT
DATA_DIR = ROOT / 'data' / 'raw'
MODEL_PATH = ROOT / 'models' / 'random_forest_classifier_v2.joblib'
OUT_DIR = ROOT / 'reports' / 'ml_evaluation_v3'
PERIODS = (2, 5, 10, 20, 50, 100)
DEPTH_THRESHOLD = 0.30
SCORE_THRESHOLD = 0.50
TARGET_PER_CLASS = 100
MAX_PER_SPATIAL_CELL = 3
SPATIAL_CELL_PIXELS = 80
SEED = 42
FEATURES = ['x_3857', 'y_3857', 'return_period_years']


def raster_path(period):
    original = DATA_DIR / f'{period}years.tif'
    compressed = DATA_DIR / f'{period}years_compressed.tif'
    return original if original.is_file() else compressed


def sample_period(src, period):
    # Random priorities produce a reproducible spatially dispersed subset.
    rng = random.Random(SEED + period)
    candidates = {0: [], 1: []}
    counts = [0, 0]
    for _, window in src.block_windows(1):
        arr = src.read(1, window=window, masked=True)
        data = np.ma.getdata(arr)
        valid = (~np.ma.getmaskarray(arr)) & np.isfinite(data) & (data > -1000) & (data < 10000)
        for cls, mask in ((0, valid & (data < DEPTH_THRESHOLD)),
                          (1, valid & (data >= DEPTH_THRESHOLD))):
            rr, cc = np.where(mask)
            counts[cls] += len(rr)
            # Keep random candidates per block to avoid massive Python loops.
            if len(rr) > 120:
                indices = rng.sample(range(len(rr)), 120)
            else:
                indices = range(len(rr))
            for i in indices:
                row = int(window.row_off + rr[i])
                col = int(window.col_off + cc[i])
                candidates[cls].append((rng.random(), row, col, float(data[rr[i], cc[i]])))
    chosen = []
    for cls in (0, 1):
        cell_counts = defaultdict(int)
        for _, row, col, depth in sorted(candidates[cls], reverse=True):
            cell = (row // SPATIAL_CELL_PIXELS, col // SPATIAL_CELL_PIXELS)
            if cell_counts[cell] >= MAX_PER_SPATIAL_CELL:
                continue
            chosen.append((row, col, depth, cls))
            cell_counts[cell] += 1
            if sum(1 for entry in chosen if entry[3] == cls) >= TARGET_PER_CLASS:
                break
    return chosen, counts


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(f'Missing model: {MODEL_PATH}')
    model = joblib.load(MODEL_PATH)
    rows = []
    coverage = []
    for period in PERIODS:
        path = raster_path(period)
        if not path.is_file():
            raise FileNotFoundError(f'Missing raster: {path}')
        with rasterio.open(path) as src:
            if src.crs is None:
                raise ValueError(f'Missing raster CRS: {path}')
            chosen, counts = sample_period(src, period)
            print(f'{period} years: raster cells below/above threshold={counts}, selected={len(chosen)}', flush=True)
            coverage.append({'period': period, 'raster_negative_pixels': counts[0],
                             'raster_positive_pixels': counts[1],
                             'selected_negative': sum(v[3] == 0 for v in chosen),
                             'selected_positive': sum(v[3] == 1 for v in chosen)})
            if not chosen:
                continue
            px, py = zip(*(src.xy(r, c, offset='center') for r, c, _, _ in chosen))
            if str(src.crs).upper() == 'EPSG:3857':
                xx, yy = px, py
            else:
                xx, yy = transform_crs(src.crs, 'EPSG:3857', list(px), list(py))
            lons, lats = transform_crs(src.crs, 'EPSG:4326', list(px), list(py))
            features = pd.DataFrame({'x_3857': xx, 'y_3857': yy,
                                     'return_period_years': [period] * len(chosen)}, columns=FEATURES)
            scores = model.predict_proba(features)[:, 1]
            for (r, c, depth, label), lat, lon, score in zip(chosen, lats, lons, scores):
                if not math.isfinite(float(score)):
                    continue
                predicted = int(float(score) >= SCORE_THRESHOLD)
                rows.append({'period': period, 'row': r, 'col': c,
                             'latitude': round(lat, 8), 'longitude': round(lon, 8),
                             'raster_depth_m': round(depth, 6), 'raster_class': label,
                             'ml_score': round(float(score), 6), 'ml_prediction': predicted,
                             'agreement': int(predicted == label)})
    output = OUT_DIR / 'ml_raster_results.csv'
    fields = ['period', 'row', 'col', 'latitude', 'longitude', 'raster_depth_m',
              'raster_class', 'ml_score', 'ml_prediction', 'agreement']
    with output.open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    def metrics(group):
        tp = sum(r['raster_class'] == 1 and r['ml_prediction'] == 1 for r in group)
        tn = sum(r['raster_class'] == 0 and r['ml_prediction'] == 0 for r in group)
        fp = sum(r['raster_class'] == 0 and r['ml_prediction'] == 1 for r in group)
        fn = sum(r['raster_class'] == 1 and r['ml_prediction'] == 0 for r in group)
        precision = tp / (tp + fp) if tp + fp else None
        recall = tp / (tp + fn) if tp + fn else None
        f1 = (2 * precision * recall / (precision + recall)
              if precision is not None and recall is not None and precision + recall else None)
        return {'n': len(group), 'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn,
                'accuracy': (tp + tn) / len(group) if group else None,
                'precision': precision, 'recall': recall, 'f1': f1}

    report = {'created_at': datetime.now().isoformat(),
              'method': 'local raster pixel centers + model.predict_proba',
              'threshold_depth_m': DEPTH_THRESHOLD, 'threshold_ml_score': SCORE_THRESHOLD,
              'sampling': {'target_per_class_per_period': TARGET_PER_CLASS,
                           'spatial_cell_pixels': SPATIAL_CELL_PIXELS,
                           'max_per_class_per_spatial_cell': MAX_PER_SPATIAL_CELL,
                           'random_seed': SEED},
              'coverage': coverage, 'overall': metrics(rows),
              'by_period': {str(p): metrics([r for r in rows if r['period'] == p]) for p in PERIODS},
              'caveat': ('Comparison against simulated raster labels, NOT independent real-world validation. '
                         'Spatial separation of sampled pixels does not ensure separation from model training data. '
                         'Class-stratified sampling changes prevalence; precision and accuracy are sample-dependent. '
                         'ML scores are not calibrated real-world flood probabilities.')}
    summary_path = OUT_DIR / 'ml_raster_summary.json'
    summary_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report['overall'], indent=2))
    print('CSV:', output)
    print('JSON:', summary_path)


if __name__ == '__main__':
    main()
