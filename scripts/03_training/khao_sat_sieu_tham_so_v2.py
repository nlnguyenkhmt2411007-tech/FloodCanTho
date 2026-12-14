"""Exploratory one-factor sensitivity study for FloodCanTho V2.
Run at the project root. Uses TRAIN and VALIDATION only. Does not overwrite Joblib.
All results are new experiments, not evidence from the original training session.
"""
import argparse
import hashlib
import json
import platform
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, ExtraTreesClassifier
from sklearn.metrics import (accuracy_score, balanced_accuracy_score,
                             confusion_matrix, precision_score, recall_score,
                             f1_score)

FEATURES = ['x_3857', 'y_3857', 'return_period_years']
COLS = ['row', 'col', *FEATURES, 'depth_m']
DEPTH_THRESHOLD = 0.30
PROBABILITY_THRESHOLD = 0.50


def load(root, name, expected_shape, expected_counts):
    path = root / 'data' / 'processed' / f'{name}_dataset_v2.csv'
    df = pd.read_csv(path)
    if df.shape != expected_shape or set(df.columns) != set(COLS):
        raise ValueError(f'Unexpected V2 shape or columns: {path}: {df.shape}')
    if not np.isfinite(df[COLS].to_numpy(dtype=float)).all() or (df.depth_m < 0).any():
        raise ValueError(f'Invalid values: {path}')
    if df.duplicated(['row', 'col', 'return_period_years']).any():
        raise ValueError(f'Duplicate pixel-scenario keys: {path}')
    if set(df.return_period_years.unique()) != {2, 5, 10, 20, 50, 100}:
        raise ValueError(f'Unexpected scenarios: {path}')
    y = (df.depth_m >= DEPTH_THRESHOLD).astype(int)
    counts = y.value_counts().sort_index().to_dict()
    if counts != expected_counts:
        raise ValueError(f'Unexpected class distribution: {path}: {counts}')
    positions = set(map(tuple, df[['row', 'col']].drop_duplicates().to_numpy()))
    return df[FEATURES], y, positions, path


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def variants(name):
    # One factor at a time; all other parameters remain fixed.
    common = dict(criterion='gini', max_depth=15, min_samples_leaf=5,
                  min_samples_split=2, class_weight='balanced', random_state=42)
    if name == 'DT':
        cls = DecisionTreeClassifier
        common.update(max_features=None, splitter='best')
    else:
        cls = RandomForestClassifier if name == 'RF' else ExtraTreesClassifier
        common.update(n_estimators=200, max_features='sqrt',
                      bootstrap=(name == 'RF'), n_jobs=-1, oob_score=False)
    changes = [('baseline', {}), ('depth_10', {'max_depth': 10}),
               ('depth_20', {'max_depth': 20}),
               ('leaf_10', {'min_samples_leaf': 10}),
               ('no_class_weight', {'class_weight': None})]
    if name != 'DT':
        changes += [('trees_100', {'n_estimators': 100})]
    for tag, change in changes:
        yield tag, cls(**(common | change))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--model', choices=['all', 'DT', 'RF', 'ET'], default='all')
    args = parser.parse_args()
    root = args.root.resolve()
    X_tr, y_tr, tr_pos, tr_path = load(root, 'train', (120000, 6), {0: 90443, 1: 29557})
    X_va, y_va, va_pos, va_path = load(root, 'validation', (60000, 6), {0: 59299, 1: 701})
    if len(tr_pos) != 20000 or len(va_pos) != 10000 or tr_pos & va_pos:
        raise ValueError('Unexpected number of positions or train/validation overlap.')
    # Use V2's existing split; no new split, no Testing access, no model overwrite.
    out = root / 'reports' / 'hyperparameter_sensitivity_v2' / datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    out.mkdir(parents=True, exist_ok=False)
    meta = dict(scope='Exploratory validation-only sensitivity; baseline retrained',
                selection='One factor at a time, fixed seed 42, fixed probability threshold 0.50',
                python=sys.version, platform=platform.platform(), sklearn=sklearn.__version__,
                pandas=pd.__version__, numpy=np.__version__, depth_threshold=DEPTH_THRESHOLD,
                probability_threshold=PROBABILITY_THRESHOLD,
                train_sha256=sha256(tr_path), validation_sha256=sha256(va_path),
                train_rows=len(X_tr), validation_rows=len(X_va),
                overlapping_positions=0, features=FEATURES,
                requested_models=args.model, completed=False)
    (out / 'metadata.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
    rows = []
    names = ['DT', 'RF', 'ET'] if args.model == 'all' else [args.model]
    for name in names:
        for tag, model in variants(name):
            print(f'Training {name} / {tag} ...', flush=True)
            model.fit(X_tr, y_tr)
            if list(model.classes_) != [0, 1]:
                raise ValueError('Unexpected class order')
            prob = model.predict_proba(X_va)[:, 1]
            pred = (prob >= PROBABILITY_THRESHOLD).astype(int)
            tn, fp, fn, tp = confusion_matrix(y_va, pred, labels=[0, 1]).ravel()
            trees = getattr(model, 'estimators_', [model])
            p = model.get_params()
            record = dict(model=name, variant=tag, max_depth=p['max_depth'],
                          min_samples_leaf=p['min_samples_leaf'],
                          n_estimators=p.get('n_estimators', 1),
                          class_weight=str(p['class_weight']), TN=int(tn), FP=int(fp),
                          FN=int(fn), TP=int(tp),
                          precision=precision_score(y_va, pred, zero_division=0),
                          recall=recall_score(y_va, pred, zero_division=0),
                          f1_score=f1_score(y_va, pred, zero_division=0),
                          accuracy=accuracy_score(y_va, pred),
                          balanced_accuracy=balanced_accuracy_score(y_va, pred),
                          total_nodes=sum(t.tree_.node_count for t in trees),
                          max_actual_depth=max(t.get_depth() for t in trees))
            rows.append(record)
            # Save after every completed configuration for traceability.
            pd.DataFrame(rows).to_csv(out / 'validation_sensitivity.csv', index=False)
            print(f'  F1={record["f1_score"]:.6f}, Recall={record["recall"]:.6f}, FP={fp}, FN={fn}', flush=True)
    results = pd.DataFrame(rows)
    results['delta_f1_vs_retrained_baseline'] = results.f1_score - results.groupby('model').f1_score.transform('first')
    results.to_csv(out / 'validation_sensitivity.csv', index=False)
    best = results.loc[results.groupby('model').f1_score.idxmax()]
    best.to_csv(out / 'highest_validation_f1_in_survey.csv', index=False)
    meta['completed'] = True
    meta['configurations_completed'] = len(results)
    (out / 'metadata.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
    print('\nVALIDATION-ONLY RESULTS (not global optimum):')
    print(results[['model', 'variant', 'precision', 'recall', 'f1_score', 'balanced_accuracy', 'FP', 'FN']].to_string(index=False))
    print('\nSAVED:', out)
    print('No Testing data read. No existing Joblib model modified.')


if __name__ == '__main__':
    main()
