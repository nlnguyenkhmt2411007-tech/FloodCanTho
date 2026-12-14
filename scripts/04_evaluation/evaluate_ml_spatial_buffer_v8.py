from pathlib import Path
import json
import numpy as np
import pandas as pd

from config.paths import ROOT
SOURCE = ROOT / 'reports' / 'ml_evaluation_v7' / 'test_distance_predictions.csv'
OUT = ROOT / 'reports' / 'ml_evaluation_v8'
THRESHOLDS = [0, 25, 50, 100, 200]
DIST = 'distance_to_nearest_train_m_approx'
REQUIRED = [DIST, 'actual_risk', 'predicted_risk', 'return_period_years', 'x_3857', 'y_3857']


def metrics(df):
    n = len(df)
    if not n:
        return dict(n=0, unique_locations=0, positive=0, negative=0,
                    tp=0, tn=0, fp=0, fn=0, recall=None,
                    precision=None, f1=None, positive_rate=None)
    y = df['actual_risk'].to_numpy(dtype=int)
    p = df['predicted_risk'].to_numpy(dtype=int)
    tp = int(((y == 1) & (p == 1)).sum())
    tn = int(((y == 0) & (p == 0)).sum())
    fp = int(((y == 0) & (p == 1)).sum())
    fn = int(((y == 1) & (p == 0)).sum())
    positive = tp + fn
    return dict(n=n, unique_locations=int(df[['x_3857', 'y_3857']].drop_duplicates().shape[0]),
                positive=positive, negative=tn + fp, tp=tp, tn=tn, fp=fp, fn=fn,
                recall=round(tp / positive, 4) if positive else None,
                precision=round(tp / (tp + fp), 4) if tp + fp else None,
                f1=round(2 * tp / (2 * tp + fp + fn), 4) if 2 * tp + fp + fn else None,
                positive_rate=round(positive / n, 5))


def main():
    if not SOURCE.exists():
        raise FileNotFoundError(f'Khong tim thay file v7: {SOURCE}')
    df = pd.read_csv(SOURCE)
    missing = sorted(set(REQUIRED) - set(df.columns))
    if missing:
        raise ValueError(f'File v7 thieu cot: {missing}')
    if df[REQUIRED].isna().any().any():
        raise ValueError('File v7 co gia tri rong trong cac cot bat buoc')
    if not np.isfinite(df[[DIST, 'x_3857', 'y_3857']].to_numpy(dtype=float)).all():
        raise ValueError('File v7 co toa do/khoang cach khong hop le')
    if (df[DIST] < 0).any():
        raise ValueError('Khoang cach am khong hop le')
    for column in ['actual_risk', 'predicted_risk']:
        if not df[column].isin([0, 1]).all():
            raise ValueError(f'{column} phai chi chua 0 va 1')

    baseline = metrics(df)
    rows = []
    period_rows = []
    for minimum in THRESHOLDS:
        kept = df.loc[df[DIST] >= minimum]
        record = {'min_distance_m_approx': minimum,
                  'retained_percent': round(100 * len(kept) / len(df), 2),
                  **metrics(kept)}
        rows.append(record)
        for period, group in kept.groupby('return_period_years', sort=True):
            period_rows.append({'min_distance_m_approx': minimum,
                                'return_period_years': int(period), **metrics(group)})

    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT / 'buffer_metrics_overall.csv', index=False, encoding='utf-8-sig')
    pd.DataFrame(period_rows).to_csv(OUT / 'buffer_metrics_by_period.csv', index=False, encoding='utf-8-sig')
    summary = {
        'source': str(SOURCE),
        'minimum_distance_thresholds_m_approx': THRESHOLDS,
        'baseline': baseline,
        'threshold_results': rows,
        'interpretation_warnings': [
            'Loc chi giu test cach diem train DUOC LAY MAU it nhat mot nguong; khong tao vung dem quanh toan bo khoi train.',
            'Khong chia lai du lieu va khong huan luyen lai mo hinh: day la phan tich do nhay, KHONG PHAI spatial buffer holdout doc lap.',
            'Cac nguong tinh theo toa do EPSG:3857, don vi ban do xap xi met, khong phai khoang cach dia dien chinh xac.',
            'Moi vi tri test co the lap lai tren 6 chu ky; so dong khong phai so vi tri doc lap.',
            'Ty le mau ngap co the thay doi sau khi loc, nen khong quy moi bien dong chi so cho khoang cach.',
            'Nhan ngap lay tu raster kich ban mo phong, khong phai quan trac ngap thuc te.'
        ]
    }
    (OUT / 'buffer_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print('=== ML V8: LOC TEST THEO KHOANG CACH TOI THIEU ===')
    print(pd.DataFrame(rows).to_string(index=False))
    print('\nDa xuat:', OUT)
    print('\nLUU Y: Day la phan tich do nhay, khong phai kiem dinh spatial holdout doc lap.')


if __name__ == '__main__':
    main()
