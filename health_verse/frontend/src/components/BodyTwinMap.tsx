import React, { useState } from 'react';
import type { RiskEstimate } from '../types';

interface Props {
  state: Record<string, number | null>;
  risks: Record<string, RiskEstimate>;
}

interface SystemSpec {
  id: string;
  label: string;
  cx: number;
  cy: number;
  vitals: (s: Record<string, number | null>) => string;
  riskKey: string | null;
}

const SYSTEMS: SystemSpec[] = [
  {
    id: 'cardiovascular',
    label: 'Cardiovascular',
    cx: 100,
    cy: 92,
    vitals: (s) => `SBP ${s?.sbp ?? 'N/A'} / DBP ${s?.dbp ?? 'N/A'} mmHg · HR ${s?.hr ?? 'N/A'} bpm`,
    riskKey: 'cvd_composite',
  },
  {
    id: 'metabolic',
    label: 'Metabolic',
    cx: 100,
    cy: 138,
    vitals: (s) => `BMI ${s?.bmi ?? 'N/A'} · Glucose ${s?.glucose ?? 'N/A'} · HbA1c ${s?.hba1c ?? 'N/A'}`,
    riskKey: 'diabetes',
  },
  {
    id: 'renal',
    label: 'Renal',
    cx: 100,
    cy: 162,
    vitals: (s) => `Creatinine ${s?.creatinine ?? 'N/A'} mg/dL`,
    riskKey: null,
  },
  {
    id: 'respiratory',
    label: 'Respiratory',
    cx: 100,
    cy: 72,
    vitals: (s) =>
      `Smoking: ${s?.smoking === 0 ? 'Never' : s?.smoking === 1 ? 'Former' : s?.smoking === 2 ? 'Current' : 'Unknown'}`,
    riskKey: null,
  },
  {
    id: 'musculoskeletal',
    label: 'Body Composition',
    cx: 100,
    cy: 204,
    vitals: (s) => `Weight ${s?.weight ?? 'N/A'} kg · 5y BMI slope ${s?.bmi_slope5y ?? 'N/A'}`,
    riskKey: 'prediabetes',
  },
];

function getBadge(sys: SystemSpec, risks: Record<string, RiskEstimate>) {
  if (!sys.riskKey || !risks?.[sys.riskKey]) return { kind: 'neutral', text: 'Observed only' };
  const r = risks[sys.riskKey];
  if (r.probability_5y != null) return { kind: 'risk', text: `${(r.probability_5y * 100).toFixed(1)}% 5y est.` };
  if (String(r.status || '').includes('Recorded condition')) return { kind: 'recorded', text: 'Recorded condition' };
  return { kind: 'neutral', text: 'Abstained' };
}

export default function BodyTwinMap({ state, risks }: Props) {
  const [selected, setSelected] = useState('cardiovascular');
  const activeSys = SYSTEMS.find((s) => s.id === selected) || SYSTEMS[0];

  return (
    <div className="twin-map-wrap">
      <div className="svg-pane">
        <svg viewBox="0 0 200 260" className="body-svg" role="img" aria-label="Interactive Patient Organ System Map">
          <circle cx="100" cy="26" r="16" fill="#dbe9e7" stroke="#5b8488" strokeWidth="1.5" />
          <path
            d="M70,52 C70,44 130,44 130,52 L144,125 L132,128 L124,78 L122,168 L130,248 L112,248 L102,178 L98,178 L88,248 L70,248 L78,168 L76,78 L68,128 L56,125 Z"
            fill="#e6f1ef"
            stroke="#5b8488"
            strokeWidth="1.5"
          />
          {SYSTEMS.map((sys) => {
            const badge = getBadge(sys, risks);
            const fill = badge.kind === 'recorded' ? '#c2410c' : badge.kind === 'risk' ? '#0f766e' : '#64748b';
            const isSel = sys.id === selected;
            return (
              <g key={sys.id} onClick={() => setSelected(sys.id)} style={{ cursor: 'pointer' }}>
                <circle cx={sys.cx} cy={sys.cy} r={isSel ? 11 : 8} fill={fill} stroke="#ffffff" strokeWidth={isSel ? 3 : 1.5} />
              </g>
            );
          })}
        </svg>
        <div className="legend">
          <span><i className="dot recorded" /> Recorded condition</span>
          <span><i className="dot risk" /> Model risk est.</span>
          <span><i className="dot neutral" /> Observed / Abstained</span>
        </div>
      </div>

      <div className="system-list">
        {SYSTEMS.map((sys) => {
          const badge = getBadge(sys, risks);
          return (
            <button
              type="button"
              key={sys.id}
              className={`sys-item ${sys.id === selected ? 'selected' : ''}`}
              onClick={() => setSelected(sys.id)}
            >
              <div className="sys-row">
                <strong>{sys.label}</strong>
                <span className={`sys-badge ${badge.kind}`}>{badge.text}</span>
              </div>
              <small>{sys.vitals(state)}</small>
            </button>
          );
        })}
        <p className="meta-line">
          Selected: <b>{activeSys.label}</b> — Distinct indicators separate recorded conditions, statistical risk estimates, and missing/abstained data.
        </p>
      </div>
    </div>
  );
}
