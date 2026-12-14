import { useState } from 'react';

// Frozen Testing V2 results (60,000 samples, threshold 0.30 m, score 0.50).
// These are offline evaluation results, never predictions for the current point.
const models = [
  { name: 'Decision Tree', short: 'DT', tn: 56739, fp: 2297, fn: 449, tp: 515, auc: 0.751939, ap: 0.114455 },
  { name: 'Random Forest v2', short: 'RF', tn: 56703, fp: 2333, fn: 503, tp: 461, auc: 0.835842, ap: 0.177065 },
  { name: 'Extra Trees', short: 'ET', tn: 54801, fp: 4235, fn: 472, tp: 492, auc: 0.843683, ap: 0.137109 },
] as const;
const number = (n: number) => n.toLocaleString('vi-VN');
const pct = (n: number) => (n * 100).toLocaleString('vi-VN', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + '%';
const decimal = (n: number) => n.toLocaleString('vi-VN', {minimumFractionDigits: 4, maximumFractionDigits: 4});
function metrics(m: typeof models[number]) {
  const precision = m.tp / (m.tp + m.fp);
  const recall = m.tp / (m.tp + m.fn);
  return {accuracy:(m.tp + m.tn)/60000, precision, recall, f1:2*precision*recall/(precision+recall), balanced:(recall + m.tn/(m.tn+m.fp))/2};
}
export function ScientificEvaluation() {
  const [index, setIndex] = useState(1);
  const m = models[index];
  const a = metrics(m);
  return <section className="fc28-evaluation" id="fc28-evaluation" aria-labelledby="fc28-eval-title">
    <header className="fc28-eval-head"><div><p className="fc28-eyebrow">NGHIÊN CỨU / TESTING V2</p><h2 id="fc28-eval-title">Đánh giá hiệu quả mô hình</h2><p>Đối chiếu ba thuật toán trên cùng tập kiểm thử độc lập.</p></div><label className="fc28-model-picker">Mô hình đánh giá<select value={index} onChange={e=>setIndex(Number(e.target.value))}>{models.map((model,i)=><option key={model.short} value={i}>{model.name}</option>)}</select></label></header>
    <div className="fc28-test-facts"><div><strong>60.000</strong><span>Mẫu kiểm thử</span></div><div><strong>964</strong><span>Mẫu lớp ngập ≥ 0,30 m</span></div><div><strong>0,50</strong><span>Ngưỡng điểm phân loại</span></div></div>
    <div className="fc28-metrics" key={m.short}>{[['Accuracy',pct(a.accuracy)],['Precision',pct(a.precision)],['Recall',pct(a.recall)],['F1-score',pct(a.f1)],['ROC-AUC',decimal(m.auc)]].map(([label,value])=><div key={label}><small>{label}</small><strong>{value}</strong></div>)}</div>
    <div className="fc28-eval-grid">
      <article className="fc28-eval-panel"><h3>Ma trận nhầm lẫn</h3><p>{m.name} · Số lượng mẫu</p><div className="fc28-table-scroll"><table><thead><tr><th scope="col">Nhãn thực tế</th><th scope="col">Dự đoán 0</th><th scope="col">Dự đoán 1</th></tr></thead><tbody><tr><th scope="row">Lớp 0</th><td className="fc28-correct"><small>TN</small><strong>{number(m.tn)}</strong></td><td className="fc28-error"><small>FP</small><strong>{number(m.fp)}</strong></td></tr><tr><th scope="row">Lớp 1</th><td className="fc28-error"><small>FN</small><strong>{number(m.fn)}</strong></td><td className="fc28-correct"><small>TP</small><strong>{number(m.tp)}</strong></td></tr></tbody></table></div><p className="fc28-caption">Lớp 1: độ sâu raster từ 0,30 m trở lên. Lớp 0: dưới ngưỡng.</p></article>
      <article className="fc28-eval-panel"><h3>So sánh Precision, Recall và F1</h3><p>Thang điểm 0–100%, tại ngưỡng 0,50.</p><div className="fc28-chart-legend"><span><i className="p"/>Precision</span><span><i className="r"/>Recall</span><span><i className="f"/>F1</span></div>{models.map(model=>{const b=metrics(model);return <div key={model.short} className="fc28-chart-group"><strong>{model.short}</strong><div>{([['p',b.precision],['r',b.recall],['f',b.f1]] as const).map(([kind,value])=><div className="fc28-bar-row" key={kind}><div className="fc28-bar-track"><span className={kind} style={{width:`${value*100}%`}}/></div><small>{pct(value)}</small></div>)}</div></div>})}</article>
      <article className="fc28-eval-panel"><h3>Khả năng phân biệt hai lớp</h3><p>ROC-AUC và Average Precision</p>{models.map(model=><div key={model.short} className="fc28-auc-row"><strong>{model.short}</strong><div><div className="fc28-bar-track"><span className="p" style={{width:`${model.auc*100}%`}}/></div><small>AUC {decimal(model.auc)} · AP {decimal(model.ap)}</small></div></div>)}<p className="fc28-caption">Extra Trees có ROC-AUC cao nhất; Decision Tree có F1 cao nhất tại ngưỡng đã chọn.</p></article>
    </div><details className="fc28-limit"><summary>Phạm vi và cách đọc kết quả</summary><p>Tập Testing V2 có 59.036 mẫu lớp 0 và 964 mẫu lớp 1. Baseline luôn chọn lớp 0 đạt Accuracy 98,39% nhưng Recall và F1 bằng 0. Vì dữ liệu mất cân bằng, cần xem đồng thời Precision, Recall, F1 và ROC-AUC. Đây là kết quả kiểm thử trên dữ liệu mô phỏng, không phải dự báo thời gian thực.</p></details>
  </section>;
}
