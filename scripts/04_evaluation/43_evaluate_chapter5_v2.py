"""Chapter 5: evaluate the three frozen V2 models without training or overwriting.
Place in FloodCanTho/scripts/04_evaluation/ and run from the project root.
"""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import platform
import sys

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    balanced_accuracy_score, confusion_matrix, classification_report,
    roc_auc_score, average_precision_score,
)

ROOT = Path(__file__).resolve().parents[2]
TEST = ROOT / 'data' / 'processed' / 'test_dataset_v2.csv'
REFERENCE = ROOT / 'reports' / 'ml_models_comparison_v2.json'
FEATURES = ['x_3857', 'y_3857', 'return_period_years']
DEPTH_THRESHOLD = 0.30
PROB_THRESHOLD = 0.50
SCENARIOS = {2: 57, 5: 75, 10: 126, 20: 186, 50: 251, 100: 269}
MODELS = {
    'DT': ('Decision Tree', 'decision_tree_classifier_v2.joblib',
           '36ad43e90a9bfc167b27120e5f26ed9879252f63cbccafa99d0c019a73e4c5f5'),
    'RF': ('Random Forest v2', 'random_forest_classifier_v2.joblib',
           '7411952db29de32c349bdd70ac1744f86c996b738ed107f64c0043127ad30911'),
    'ET': ('Extra Trees', 'extra_trees_classifier_v2.joblib',
           '9258b2cae5a55b2ebc21d74892eec25303886f3990a755073b8dc07b0a265e5e'),
}


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def metrics(name, y, p):
    pred = (p >= PROB_THRESHOLD).astype(int)
    tn, fp, fn, tp = map(int, confusion_matrix(y, pred, labels=[0, 1]).ravel())
    return {
        'model': name, 'test_samples': len(y),
        'accuracy': float(accuracy_score(y, pred)),
        'precision': float(precision_score(y, pred, zero_division=0)),
        'recall': float(recall_score(y, pred, zero_division=0)),
        'f1_score': float(f1_score(y, pred, zero_division=0)),
        'specificity': tn / (tn + fp),
        'balanced_accuracy': float(balanced_accuracy_score(y, pred)),
        'roc_auc': float(roc_auc_score(y, p)),
        'average_precision': float(average_precision_score(y, p)),
        'tn': tn, 'fp': fp, 'fn': fn, 'tp': tp,
    }, pred


def main():
    print('CHAPTER 5 - FROZEN V2 EVALUATION')
    print('ROOT:', ROOT)
    paths = {key: ROOT / 'models' / item[1] for key, item in MODELS.items()}
    before = {key: sha256(path) for key, path in paths.items()}
    for key, (_, _, expected) in MODELS.items():
        require(before[key] == expected, f'{key}: SHA-256 differs from Chapter 4')
        print(key, 'SHA-256: OK', before[key])

    test_hash = sha256(TEST)
    reference_hash = sha256(REFERENCE)
    old = json.loads(REFERENCE.read_text(encoding='utf-8-sig'))
    require(old['features'] == FEATURES and old['depth_threshold_m'] == DEPTH_THRESHOLD
            and old['probability_threshold'] == PROB_THRESHOLD, 'Reference settings differ')
    old_by_name = {r['model']: r for r in old['results']}
    require(set(old_by_name) == {item[0] for item in MODELS.values()}, 'Reference model names differ')

    test = pd.read_csv(TEST)
    required = ['row', 'col', 'depth_m', *FEATURES]
    require(set(required).issubset(test.columns), 'Missing required CSV columns')
    require(len(test) == 60000, 'Expected 60,000 test records')
    require(np.isfinite(test[required].to_numpy(dtype=float)).all(), 'Missing or non-finite values')
    require((test['depth_m'] >= 0).all(), 'Negative depth')
    require(not test.duplicated(['row', 'col', 'return_period_years']).any(), 'Duplicate pixel/scenario key')
    require(len(test[['row', 'col']].drop_duplicates()) == 10000, 'Expected 10,000 unique pixels')
    require(set(test['return_period_years']) == set(SCENARIOS), 'Unexpected scenarios')
    counts = test.groupby(['row', 'col'])['return_period_years'].nunique()
    require(counts.eq(6).all(), 'Expected six scenarios per pixel')
    X = test[FEATURES]
    y = (test['depth_m'] >= DEPTH_THRESHOLD).astype(int)
    require(int(y.sum()) == 964, 'Expected 964 positive labels')
    for scenario, positive in SCENARIOS.items():
        mask = test['return_period_years'].eq(scenario)
        require(int(mask.sum()) == 10000 and int(y[mask].sum()) == positive,
                f'Scenario {scenario}: counts differ from Chapter 3')
    print('TEST: OK | records=60000 | pixels=10000 | class0=59036 | class1=964')

    rows, reports, comparison = [], {}, []
    predictions = test.copy()
    predictions['reference_label'] = y
    for key, (name, _, _) in MODELS.items():
        model = joblib.load(paths[key])
        require(list(model.classes_) == [0, 1], f'{key}: class order differs')
        require(int(model.n_features_in_) == len(FEATURES), f'{key}: feature count differs')
        require(list(getattr(model, 'feature_names_in_', [])) == FEATURES,
                f'{key}: saved feature names differ or unavailable')
        p = np.asarray(model.predict_proba(X)[:, 1], dtype=float)
        require(p.shape == (len(y),) and np.isfinite(p).all() and ((p >= 0) & (p <= 1)).all(),
                f'{key}: invalid probabilities')
        result, pred = metrics(name, y, p)
        result['model_id'] = key
        previous = old_by_name[name]
        diffs = []
        for field in ('test_samples', 'tn', 'fp', 'fn', 'tp'):
            if result[field] != previous[field]:
                diffs.append(field)
        for field in ('precision', 'recall', 'f1_score', 'balanced_accuracy'):
            if not np.isclose(result[field], previous[field], rtol=0, atol=1e-10):
                diffs.append(field)
        comparison.append({'model': key, 'matches_original_json': not diffs, 'different_fields': diffs})
        print(f'{key}: original JSON:', 'MATCH' if not diffs else f'MISMATCH {diffs}')
        rows.append(result)
        reports[key] = classification_report(y, pred, labels=[0, 1], output_dict=True, zero_division=0)
        predictions[f'{key}_probability'] = p
        predictions[f'{key}_prediction'] = pred
        predictions[f'{key}_outcome'] = np.select(
            [(y == 0) & (pred == 0), (y == 0) & (pred == 1), (y == 1) & (pred == 0)],
            ['TN', 'FP', 'FN'], default='TP')

    baseline, pred = metrics('Always class 0', y, np.zeros(len(y)))
    baseline['model_id'] = 'BASE'
    rows.append(baseline)
    reports['BASE'] = classification_report(y, pred, labels=[0, 1], output_dict=True, zero_division=0)

    after = {key: sha256(path) for key, path in paths.items()}
    require(before == after, 'Model files changed during evaluation')
    require(test_hash == sha256(TEST), 'Testing CSV changed during evaluation')
    require(reference_hash == sha256(REFERENCE), 'Original JSON changed during evaluation')

    out = ROOT / 'reports' / 'chapter5' / datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    out.mkdir(parents=True, exist_ok=False)
    summary = pd.DataFrame(rows)
    summary.to_csv(out / 'model_metrics.csv', index=False, encoding='utf-8-sig')
    report_rows = []
    for key, report in reports.items():
        for label, values in report.items():
            if isinstance(values, dict):
                report_rows.append({'model_id': key, 'label': label, **values})
    pd.DataFrame(report_rows).to_csv(out / 'classification_reports.csv', index=False, encoding='utf-8-sig')
    predictions.to_csv(out / 'test_predictions.csv', index=False, encoding='utf-8-sig')
    manifest = {
        'timestamp_local': datetime.now().isoformat(),
        'python': sys.version, 'platform': platform.platform(), 'sklearn': sklearn.__version__,
        'pandas': pd.__version__, 'numpy': np.__version__, 'joblib': joblib.__version__,
        'test_path': str(TEST), 'test_sha256': test_hash, 'reference_json_sha256': reference_hash,
        'features': FEATURES, 'depth_threshold_m': DEPTH_THRESHOLD, 'probability_threshold': PROB_THRESHOLD,
        'model_sha256_before': before, 'model_sha256_after': after,
        'original_json_comparison': comparison, 'results': rows, 'classification_reports': reports,
        'all_original_metrics_match': all(r['matches_original_json'] for r in comparison),
        'no_fit_or_model_dump': True,
    }
    (out / 'evaluation_manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    print('\nMETRICS (0 to 1):')
    cols = ['model_id', 'accuracy', 'precision', 'recall', 'f1_score', 'specificity',
            'balanced_accuracy', 'roc_auc', 'average_precision', 'tn', 'fp', 'fn', 'tp']
    print(summary[cols].to_string(index=False, float_format=lambda v: f'{v:.6f}'))
    print('\nModel files, Testing CSV and original JSON unchanged: OK')
    print('SAVED:', out)
    if not manifest['all_original_metrics_match']:
        print('AUDIT: MISMATCH - investigate before using new numbers in report')
        sys.exit(2)
    print('AUDIT: PASS - all three models reproduce original JSON')


if __name__ == '__main__':
    main()
