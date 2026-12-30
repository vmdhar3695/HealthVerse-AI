import React from 'react';
import type { ShapDriver, VitalForecast } from '../types';

export function ShapBarList({ drivers }: { drivers: ShapDriver[] }) {
  const maxAbs = Math.max(0.01, ...drivers.map((d) => Math.abs(d.contribution)));
  return (
    <div className="shap-list">
      {drivers.map((d) => {
        const pct = Math.min(100, (Math.abs(d.contribution) / maxAbs) * 100);
        const pos = d.contribution >= 0;
        return (
          <div key={d.feature} className="shap-item">
            <div className="shap-meta">
              <span>{d.feature} ({d.value ?? 'imputed'})</span>
              <span className={pos ? 'pos' : 'neg'}>
                {pos ? '+' : ''}{d.contribution.toFixed(3)}
              </span>
            </div>
            <div className="shap-track">
              <div className={`shap-fill ${pos ? 'pos' : 'neg'}`} style={{ width: `${pct}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function VitalSparkline({ label, info }: { label: string; info: VitalForecast }) {
  const pts = info.history.map((h) => h.value);
  const proj = info.projections?.map((p) => p.predicted) || [];
  const allVals = [...pts, ...proj];
  if (allVals.length < 2) {
    return (
      <article className="risk-card">
        <strong>{label.toUpperCase()}</strong>
        <p><small>{info.status}</small></p>
      </article>
    );
  }

  const minV = Math.min(...allVals) - 2;
  const maxV = Math.max(...allVals) + 2;
  const span = maxV - minV || 1;
  const w = 240;
  const h = 76;
  const n = allVals.length;
  const coords = allVals.map((v, i) => {
    const x = 10 + (i / (n - 1)) * (w - 20);
    const y = h - 10 - ((v - minV) / span) * (h - 20);
    return [x, y] as const;
  });

  const histEnd = Math.max(0, pts.length - 1);
  const histPath = coords
    .slice(0, pts.length)
    .map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`)
    .join(' ');
  const projPath =
    proj.length > 0
      ? coords
          .slice(histEnd)
          .map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`)
          .join(' ')
      : '';

  return (
    <article className="risk-card">
      <div className="risk-head">
        <strong>{label.toUpperCase()}</strong>
        {info.test_mae != null && <span className="pill-mini">MAE ±{info.test_mae}</span>}
      </div>
      <small>{info.status}</small>
      <svg viewBox={`0 0 ${w} ${h}`} className="spark-svg" aria-label={`${label} trend chart`}>
        <path d={histPath} fill="none" stroke="#0f766e" strokeWidth="2.2" />
        {projPath && <path d={projPath} fill="none" stroke="#0284c7" strokeWidth="2.2" strokeDasharray="4 3" />}
        {coords.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r="2.6" fill={i < pts.length ? '#0f766e' : '#0284c7'} />
        ))}
      </svg>
      {info.projections?.map((p) => (
        <div key={p.days_ahead} className="meta-line">
          +{p.days_ahead}d: <b>{p.predicted}</b> <small>[{p.ci_low} – {p.ci_high}]</small>
        </div>
      ))}
    </article>
  );
}

export function MetricBarChart({
  title,
  items,
}: {
  title: string;
  items: Array<{ label: string; value: number; max?: number; suffix?: string }>;
}) {
  return (
    <article className="risk-card">
      <strong>{title}</strong>
      <div className="shap-list" style={{ marginTop: 10 }}>
        {items.map((it) => {
          const pct = Math.min(100, (it.value / (it.max || 1)) * 100);
          return (
            <div key={it.label} className="shap-item">
              <div className="shap-meta">
                <span>{it.label}</span>
                <b>{it.value.toFixed(3)}{it.suffix || ''}</b>
              </div>
              <div className="shap-track">
                <div className="shap-fill neg" style={{ width: `${pct}%` }} />
              </div>
            </div>
          );
        })}
      </div>
    </article>
  );
}
