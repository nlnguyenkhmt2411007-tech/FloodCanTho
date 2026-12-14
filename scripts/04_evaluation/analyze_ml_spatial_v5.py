"""FloodCanTho: spatial diagnostics of sampled simulated-raster predictions.
No changes to backend, model, or frontend. Not independent validation.
"""
from pathlib import Path
import json
import pandas as pd
import numpy as np

from config.paths import ROOT
SOURCE = ROOT / 'reports' / 'ml_evaluation_v3' / 'ml_raster_results.csv'
OUTPUT = ROOT / 'reports' / 'ml_evaluation_v5'
CELL_PIXELS = 500
MIN_POSITIVE_FOR_COMPARISON = 10


def main():
    if not SOURCE.is_file():
        raise FileNotFoundError(f'Khong tim thay CSV: {SOURCE}')
    df = pd.read_csv(SOURCE)
    needed = {'period','row','col','latitude','longitude','raster_depth_m','raster_class','ml_score','ml_prediction'}
    missing = needed - set(df.columns)
    if missing:
        raise ValueError(f'CSV thieu cot: {sorted(missing)}')
    if df.empty:
        raise ValueError('CSV khong co du lieu')
    for name in needed:
        df[name] = pd.to_numeric(df[name], errors='raise')
    if df[list(needed)].isna().any().any():
        raise ValueError('CSV co gia tri trong o trong cot bat buoc')
    if not df['raster_class'].isin([0,1]).all() or not df['ml_prediction'].isin([0,1]).all():
        raise ValueError('Nhan phan loai phai la 0 hoac 1')

    df['cell_row'] = (df['row'] // CELL_PIXELS).astype(int)
    df['cell_col'] = (df['col'] // CELL_PIXELS).astype(int)
    df['cell_id'] = df['cell_row'].map(lambda x:f'R{x:02d}') + '_' + df['cell_col'].map(lambda x:f'C{x:02d}')
    df['tp'] = ((df.raster_class == 1) & (df.ml_prediction == 1)).astype(int)
    df['fn'] = ((df.raster_class == 1) & (df.ml_prediction == 0)).astype(int)
    df['fp'] = ((df.raster_class == 0) & (df.ml_prediction == 1)).astype(int)
    df['tn'] = ((df.raster_class == 0) & (df.ml_prediction == 0)).astype(int)

    def aggregate(keys):
        out = df.groupby(keys, as_index=False).agg(
            samples=('period','size'), positive=('raster_class','sum'),
            tp=('tp','sum'),fn=('fn','sum'),fp=('fp','sum'),tn=('tn','sum'),
            mean_lat=('latitude','mean'),mean_lon=('longitude','mean'),
            max_depth_m=('raster_depth_m','max'))
        out['recall'] = np.where(out.positive > 0, out.tp / out.positive.replace(0,np.nan), np.nan)
        out['miss_rate'] = np.where(out.positive > 0, out.fn / out.positive.replace(0,np.nan), np.nan)
        out['enough_positive_for_comparison'] = out.positive >= MIN_POSITIVE_FOR_COMPARISON
        return out

    OUTPUT.mkdir(parents=True, exist_ok=True)
    cells = aggregate(['cell_row','cell_col','cell_id'])
    periods = aggregate(['period','cell_row','cell_col','cell_id'])
    cells.to_csv(OUTPUT / 'spatial_cells_overall.csv',index=False,encoding='utf-8-sig')
    periods.to_csv(OUTPUT / 'spatial_cells_by_period.csv',index=False,encoding='utf-8-sig')
    missed = df[df.fn == 1].copy()
    missed.to_csv(OUTPUT / 'missed_points_with_cells.csv',index=False,encoding='utf-8-sig')
    ranking = cells[cells.enough_positive_for_comparison].sort_values(['miss_rate','positive'],ascending=[False,False])
    ranking.to_csv(OUTPUT / 'priority_cells.csv',index=False,encoding='utf-8-sig')

    summary = {
        'source':str(SOURCE),'n':int(len(df)),
        'cell_pixels':CELL_PIXELS,
        'min_positive_for_comparison':MIN_POSITIVE_FOR_COMPARISON,
        'total_cells_with_samples':int(len(cells)),
        'cells_with_positive_samples':int((cells.positive>0).sum()),
        'cells_with_enough_positive_samples':int(len(ranking)),
        'tp':int(df.tp.sum()),'tn':int(df.tn.sum()),'fp':int(df.fp.sum()),'fn':int(df.fn.sum()),
        'top_priority_cells':ranking.head(10)[['cell_id','positive','tp','fn','miss_rate','mean_lat','mean_lon']].to_dict('records'),
        'limitations':[
            'Raster-derived simulated labels; not observed real floods.',
            'Cells are pixel-grid groupings; comparisons assume common raster grid alignment across periods.',
            'Counts reflect class-stratified sampled points, not geographic flood prevalence.',
            'Sampling cells does not establish separation from model training data.',
            'Small sample cells have unstable recall; ranking excludes cells with fewer than 10 positive samples.'
        ]
    }
    (OUTPUT / 'spatial_summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf-8')
    try:
        import matplotlib.pyplot as plt
        from matplotlib.colors import Normalize
        fig,ax=plt.subplots(figsize=(9,7))
        plot_cells=cells[cells.positive>0]
        scatter=ax.scatter(plot_cells.mean_lon,plot_cells.mean_lat,c=plot_cells.miss_rate,s=35+plot_cells.positive*5,cmap='YlOrRd',vmin=0,vmax=1,edgecolors='black',linewidths=.5)
        for row in ranking.head(8).itertuples():
            ax.annotate(row.cell_id,(row.mean_lon,row.mean_lat),xytext=(3,4),textcoords='offset points',fontsize=8)
        fig.colorbar(scatter,ax=ax,label='Miss rate among sampled raster-positive cases')
        ax.set(xlabel='Longitude',ylabel='Latitude',title='FloodCanTho: sampled ML miss rate by spatial cell')
        fig.tight_layout();fig.savefig(OUTPUT/'spatial_miss_rate.png',dpi=170);plt.close(fig)
    except ImportError:
        print('Matplotlib chua cai: bo qua PNG, CSV va JSON van duoc xuat.')
    print(json.dumps({k:v for k,v in summary.items() if k!='top_priority_cells' and k!='limitations'},indent=2,ensure_ascii=False))
    print('Da xuat:',OUTPUT)

if __name__=='__main__':
    main()
