from pathlib import Path
import json
import numpy as np
import pandas as pd
import joblib
from scipy.spatial import cKDTree
from sklearn.metrics import confusion_matrix, precision_score, recall_score, f1_score

from config.paths import ROOT
DATA = ROOT / 'data' / 'processed'
OUT = ROOT / 'reports' / 'ml_evaluation_v7'
MODEL = ROOT / 'models' / 'random_forest_classifier_v2.joblib'
FEATURES = ['x_3857', 'y_3857', 'return_period_years']
BINS = [0, 25, 50, 100, 200, 500, 1000, float('inf')]
LABELS = ['0-25', '25-50', '50-100', '100-200', '200-500', '500-1000', '>=1000']

def evaluate(group):
    if group.empty:
        return {'n': 0, 'positive': 0, 'negative': 0,
                'tp': 0, 'tn': 0, 'fp': 0, 'fn': 0,
                'recall': None, 'precision': None, 'f1': None}
    y = group['actual_risk'].to_numpy(dtype=int)
    pred = group['predicted_risk'].to_numpy(dtype=int)
    tn, fp, fn, tp = [int(v) for v in confusion_matrix(y, pred, labels=[0, 1]).ravel()]
    positives = tp + fn
    negatives = tn + fp
    return {'n':len(group), 'positive':positives, 'negative':negatives,
            'tp':tp, 'tn':tn, 'fp':fp, 'fn':fn,
            'recall':round(tp/positives, 4) if positives else None,
            'precision':round(tp/(tp+fp), 4) if tp+fp else None,
            'f1':round(2*tp/(2*tp+fp+fn), 4) if 2*tp+fp+fn else None}

def main():
    train = pd.read_csv(DATA/'train_dataset_v2.csv')
    test = pd.read_csv(DATA/'test_dataset_v2.csv')
    for name, frame in [('train',train),('test',test)]:
        missing = set(FEATURES + ['depth_m'])-set(frame.columns)
        if missing: raise ValueError(f'{name} missing columns: {sorted(missing)}')
        if not np.isfinite(frame[FEATURES].to_numpy(dtype=float)).all():
            raise ValueError(f'{name} has invalid feature values')
    # 6 scenarios reuse the same spatial locations. Drop duplicates for spatial nearest-neighbor tree.
    train_xy = train[['x_3857','y_3857']].drop_duplicates().to_numpy(dtype=float)
    test_xy = test[['x_3857','y_3857']].to_numpy(dtype=float)
    tree = cKDTree(train_xy)
    distances, _ = tree.query(test_xy, k=1)
    model = joblib.load(MODEL)
    probabilities = model.predict_proba(test[FEATURES])[:,1]
    test = test.copy()
    test['distance_to_nearest_train_m_approx'] = distances
    test['actual_risk'] = (test['depth_m'] >= 0.30).astype(int)
    test['ml_score'] = probabilities
    test['predicted_risk'] = (probabilities >= 0.50).astype(int)
    test['distance_band_m_approx'] = pd.cut(distances, bins=BINS, labels=LABELS, right=False)
    OUT.mkdir(parents=True, exist_ok=True)
    test.to_csv(OUT/'test_distance_predictions.csv',index=False,encoding='utf-8-sig')
    rows=[]
    for band, group in test.groupby('distance_band_m_approx',observed=False):
        if group.empty:
            continue
        rows.append({'distance_band_m_approx':str(band), **evaluate(group)})
    pd.DataFrame(rows).to_csv(OUT/'metrics_by_distance.csv',index=False,encoding='utf-8-sig')
    period_rows=[]
    for period, group in test.groupby('return_period_years'):
        period_rows.append({'return_period_years':int(period), **evaluate(group)})
    pd.DataFrame(period_rows).to_csv(OUT/'metrics_by_period.csv',index=False,encoding='utf-8-sig')
    # Validate train/test unique pixel coordinates; a positive count signals overlap.
    exact_overlap = len(set(map(tuple, train_xy)) & set(map(tuple, np.unique(test_xy,axis=0))))
    report = {'train_rows':len(train),'test_rows':len(test),
              'train_unique_xy':len(train_xy),'test_unique_xy':len(np.unique(test_xy,axis=0)),
              'overlapping_train_test_xy':exact_overlap,
              'distance_min_m_approx':float(np.min(distances)),
              'distance_median_m_approx':float(np.median(distances)),
              'distance_p90_m_approx':float(np.percentile(distances,90)),
              'distance_max_m_approx':float(np.max(distances)),
              'overall':evaluate(test),
              'warnings':['Distances are planar EPSG:3857 map units, approximate meters, not geodesic distance.',
                          'Each test location occurs across six return periods; rows are not independent.',
                          'Nearest sampled training point is not the same as nearest training block.',
                          'No buffer or retraining: this is a distance-stratified diagnostic, not a spatially independent holdout.',
                          'Raster-derived flood labels are simulated scenario labels, not observed flood events.']}
    (OUT/'distance_summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    print('\nMETRICS BY DISTANCE:')
    print(pd.DataFrame(rows).to_string(index=False))
    print('\nSaved to:',OUT)

if __name__ == '__main__':
    main()
