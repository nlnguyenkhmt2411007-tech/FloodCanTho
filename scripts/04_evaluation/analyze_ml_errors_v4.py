"""FloodCanTho: offline diagnostic of v3 simulated-raster evaluation CSV."""
from pathlib import Path
import json
import pandas as pd

from config.paths import ROOT
SOURCE = ROOT / 'reports' / 'ml_evaluation_v3' / 'ml_raster_results.csv'
if not SOURCE.exists():
    SOURCE = ROOT / 'ml_raster_results.csv'
OUT = ROOT / 'reports' / 'ml_evaluation_v4'
OUT.mkdir(parents=True, exist_ok=True)
if not SOURCE.exists():
    raise SystemExit('Khong tim thay ml_raster_results.csv; dat file trong reports/ml_evaluation_v3/')
df = pd.read_csv(SOURCE)
needed = {'period','latitude','longitude','raster_depth_m','raster_class','ml_score'}
if not needed.issubset(df.columns):
    raise SystemExit(f'Thieu cot: {needed-set(df.columns)}')
for name in ['period','latitude','longitude','raster_depth_m','raster_class','ml_score']:
    df[name] = pd.to_numeric(df[name], errors='raise')
if df[list(needed)].isna().any().any() or not df.ml_score.between(0,1).all():
    raise SystemExit('CSV co gia tri thieu/diem ML ngoai 0..1')
if not df.raster_class.isin([0,1]).all():
    raise SystemExit('Nhãn raster phai la 0 hoac 1')
if not (df.raster_class == (df.raster_depth_m >= .30).astype(int)).all():
    raise SystemExit('Nhan raster khong khop nguong 0.30m')

def metric(g, t):
    y=g.raster_class.astype(int)
    p=(g.ml_score>=t).astype(int)
    tp=int(((y==1)&(p==1)).sum()); tn=int(((y==0)&(p==0)).sum())
    fp=int(((y==0)&(p==1)).sum()); fn=int(((y==1)&(p==0)).sum())
    prec=tp/(tp+fp) if tp+fp else None
    rec=tp/(tp+fn) if tp+fn else None
    return dict(threshold=t,n=len(g),tp=tp,tn=tn,fp=fp,fn=fn,
                accuracy=(tp+tn)/len(g),precision=prec,recall=rec,
                f1=2*prec*rec/(prec+rec) if prec is not None and rec is not None and prec+rec else None)

thresholds=[round(x/100,2) for x in range(10,91,5)]
thresholds.append(.5)
thresholds=sorted(set(thresholds))
rows=[metric(df,t) for t in thresholds]
pd.DataFrame(rows).to_csv(OUT/'threshold_comparison.csv',index=False,encoding='utf-8-sig')
per=[]
for period,g in df.groupby('period',sort=True):
    for t in [0.3,0.4,0.5]:
        per.append({'period':int(period),**metric(g,t)})
pd.DataFrame(per).to_csv(OUT/'threshold_by_period.csv',index=False,encoding='utf-8-sig')
fn=df[(df.raster_class==1)&(df.ml_score<.5)].copy()
fn['missed_type']=pd.cut(fn.raster_depth_m,bins=[.3,.5,1,float('inf')],labels=['0.30-0.50m','0.50-1.00m','>=1.00m'],include_lowest=True)
fn.sort_values(['raster_depth_m'],ascending=False).to_csv(OUT/'missed_flood_points.csv',index=False,encoding='utf-8-sig')
summary={'source':str(SOURCE),'n':len(df),'baseline':metric(df,.5),
         'thresholds':{str(t):metric(df,t) for t in [.3,.4,.5]},
         'missed_depth_summary':{'count':len(fn),'mean_m':float(fn.raster_depth_m.mean()) if len(fn) else None,
          'median_m':float(fn.raster_depth_m.median()) if len(fn) else None,
          'max_m':float(fn.raster_depth_m.max()) if len(fn) else None},
         'missed_depth_groups':{str(k):int(v) for k,v in fn.missed_type.value_counts().items()},
         'note':'In-sample diagnostic of selected simulated-raster pixels; NOT independent validation or calibrated real flood probability.'}
(OUT/'error_analysis_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(8,5))
    ax.scatter(df.loc[df.raster_class==0,'longitude'],df.loc[df.raster_class==0,'latitude'],s=5,alpha=.18,label='Raster below 0.30m')
    ax.scatter(df.loc[(df.raster_class==1)&(df.ml_score>=.5),'longitude'],df.loc[(df.raster_class==1)&(df.ml_score>=.5),'latitude'],s=12,alpha=.55,label='Detected flood')
    ax.scatter(fn.longitude,fn.latitude,s=18,marker='x',label='Missed flood')
    ax.set(xlabel='Longitude',ylabel='Latitude',title='FloodCanTho: simulated-raster sample locations')
    ax.legend(fontsize=8);fig.tight_layout();fig.savefig(OUT/'missed_flood_map.png',dpi=160);plt.close(fig)
    fig,ax=plt.subplots(figsize=(8,5))
    td=pd.DataFrame(rows)
    ax.plot(td.threshold,td.recall,label='Recall');ax.plot(td.threshold,td.precision,label='Precision');ax.plot(td.threshold,td.f1,label='F1')
    ax.axvline(.5,ls='--',color='gray',label='Current threshold 0.50')
    ax.set(xlabel='ML score threshold',ylabel='Metric on selected sample',ylim=(0,1.05),title='Threshold sensitivity (diagnostic only)')
    ax.legend();fig.tight_layout();fig.savefig(OUT/'threshold_metrics.png',dpi=160);plt.close(fig)
except ImportError:
    print('Matplotlib chua cai; bo qua bieu do, van xuat CSV va JSON.')
print(json.dumps(summary,ensure_ascii=False,indent=2))
print('Da xuat:',OUT)
