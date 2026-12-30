import React, { useState } from 'react';
import BodyTwinMap from '../../components/BodyTwinMap';
import type { SimulationResponse, TwinResponse, VitalForecast } from '../../types';

interface Props {
  pid: string;
  busy: boolean;
  call: <T = unknown>(path: string, opts?: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown; form?: boolean }) => Promise<T | null>;
}

export default function HealthTwinPanel({ pid, busy, call }: Props) {
  const [twinData, setTwinData] = useState<TwinResponse | null>(null);
  const [forecastData, setForecastData] = useState<Record<string, VitalForecast> | null>(null);
  const [simResult, setSimResult] = useState<SimulationResponse | null>(null);
  const [twinHistory, setTwinHistory] = useState<TwinResponse[] | null>(null);

  const [simMode, setSimMode] = useState<'predictive' | 'causal'>('predictive');
  const [simBmi, setSimBmi] = useState(25);
  const [simSbp, setSimSbp] = useState(120);
  const [simSmoking, setSimSmoking] = useState(0);
  const [obsCode, setObsCode] = useState('8480-6');
  const [obsVal, setObsVal] = useState('126');

  async function loadTwin() {
    const d = await call<TwinResponse>('/twin/' + pid);
    if (d) {
      setTwinData(d);
      if (d.state?.bmi != null) setSimBmi(Math.round(d.state.bmi * 10) / 10);
      if (d.state?.sbp != null) setSimSbp(Math.round(d.state.sbp));
      if (d.state?.smoking != null) setSimSmoking(d.state.smoking);
    }
  }

  return (
    <>
      <section>
        <h2>Digital Twin State, Organ Map &amp; Calibrated Risk</h2>
        <button disabled={!pid || busy} onClick={loadTwin}>Refresh HealthTwin</button>
        <button
          disabled={!pid || busy}
          onClick={async () => {
            const f = await call<{ forecasts: Record<string, VitalForecast> }>(`/twin/${pid}/forecast`);
            if (f) setForecastData(f.forecasts);
          }}
        >
          Load Vital Forecasts
        </button>
        <button
          disabled={!pid || busy}
          onClick={async () => {
            const h = await call<TwinResponse[]>(`/twin/${pid}/history`);
            if (h) setTwinHistory(h);
          }}
        >
          Load Version History
        </button>

        {twinData && (
          <>
            <h3>Interactive Organ System Map</h3>
            <BodyTwinMap state={twinData.state} risks={twinData.risks} />
            <h3>5-Year Incident Risk Predictions &amp; SHAP Explanations</h3>
            <div className="risk-grid">
              {Object.entries(twinData.risks).map(([disease, info]) => (
                <article key={disease} className="risk-card">
                  <div className="risk-head">
                    <strong>{disease.replace('_', ' ').toUpperCase()}</strong>
                    {info.probability_5y != null ? (
                      <span className="prob">{(info.probability_5y * 100).toFixed(1)}%</span>
                    ) : (
                      <span className="abstain-badge">Abstained / N/A</span>
                    )}
                  </div>
                  <small>{info.status}</small>
                  {info.model && (
                    <div className="meta-line">
                      Model: <b>{info.model}</b> · AUROC {info.validation_auroc} · ECE {info.calibration_ece}
                    </div>
                  )}
                  {info.ood_features && info.ood_features.length > 0 && (
                    <div className="warn-text">Out-of-range features: {info.ood_features.join(', ')}</div>
                  )}
                  {info.top_drivers && info.top_drivers.length > 0 && (
                    <ul className="drivers">
                      {info.top_drivers.map((d) => (
                        <li key={d.feature}>
                          <span>{d.feature} ({d.value ?? 'imputed'})</span>
                          <span className={d.contribution >= 0 ? 'pos' : 'neg'}>
                            {d.contribution >= 0 ? '+' : ''}{d.contribution}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </article>
              ))}
            </div>
          </>
        )}
      </section>

      <section>
        <h2>Dual-Mode What-If Lifestyle Simulator</h2>
        <div className="form-row">
          <label>
            Mode
            <select value={simMode} onChange={(e) => setSimMode(e.target.value as 'predictive' | 'causal')}>
              <option value="predictive">Predictive Scenario (ML recalculation)</option>
              <option value="causal">Causal Research Mode (Stated Assumptions)</option>
            </select>
          </label>
          <label>
            BMI ({simBmi})
            <input type="range" min="16" max="45" step="0.5" value={simBmi} onChange={(e) => setSimBmi(+e.target.value)} />
          </label>
          <label>
            Systolic BP ({simSbp} mmHg)
            <input type="range" min="90" max="190" step="2" value={simSbp} onChange={(e) => setSimSbp(+e.target.value)} />
          </label>
          <label>
            Smoking
            <select value={simSmoking} onChange={(e) => setSimSmoking(+e.target.value)}>
              <option value={0}>Never smoker</option>
              <option value={1}>Former smoker</option>
              <option value={2}>Current smoker</option>
            </select>
          </label>
        </div>
        <button
          disabled={!pid || busy}
          onClick={async () => {
            const res = await call<SimulationResponse>(`/twin/${pid}/simulate`, {
              method: 'POST',
              body: { mode: simMode, bmi: simBmi, sbp: simSbp, smoking: simSmoking },
            });
            if (res) setSimResult(res);
          }}
        >
          Run What-If Simulation
        </button>

        {simResult && (
          <div className="sim-box">
            <p className="meta-line"><b>Notice:</b> {simResult.notice}</p>
            <div className="risk-grid">
              {Object.entries(simResult.comparison).map(([k, c]) => (
                <article key={k} className="risk-card">
                  <strong>{k.replace('_', ' ').toUpperCase()}</strong>
                  {c.baseline_prob != null && c.scenario_prob != null ? (
                    <p>
                      Baseline: <b>{(c.baseline_prob * 100).toFixed(2)}%</b> → Scenario:{' '}
                      <b>{(c.scenario_prob * 100).toFixed(2)}%</b> ({(c.delta || 0) >= 0 ? '+' : ''}
                      {((c.delta || 0) * 100).toFixed(2)} pp)
                    </p>
                  ) : (
                    <p><small>{c.status}</small></p>
                  )}
                  {c.uncertainty_interval && (
                    <small>
                      95% sensitivity band: {(c.uncertainty_interval[0] * 100).toFixed(1)}% –{' '}
                      {(c.uncertainty_interval[1] * 100).toFixed(1)}%
                    </small>
                  )}
                </article>
              ))}
            </div>
          </div>
        )}
      </section>

      <section>
        <h2>Sync New Observation / Wearable Reading</h2>
        <div className="form-row">
          <label>
            Measurement
            <select value={obsCode} onChange={(e) => setObsCode(e.target.value)}>
              <option value="8480-6">Systolic BP (mmHg)</option>
              <option value="8462-4">Diastolic BP (mmHg)</option>
              <option value="8867-4">Heart Rate (/min)</option>
              <option value="39156-5">BMI (kg/m2)</option>
              <option value="2339-0">Glucose (mg/dL)</option>
              <option value="4548-4">HbA1c (%)</option>
            </select>
          </label>
          <label>Value<input value={obsVal} onChange={(e) => setObsVal(e.target.value)} /></label>
          <button
            disabled={!pid || busy}
            onClick={async () => {
              const r = await call<{ updated_twin?: TwinResponse }>('/observations', {
                method: 'POST',
                body: { patient_id: pid, code: obsCode, value: Number(obsVal), source: 'wearable_sync' },
              });
              if (r?.updated_twin) setTwinData(r.updated_twin);
            }}
          >
            Sync &amp; Update Twin
          </button>
        </div>
      </section>

      {forecastData && (
        <section>
          <h2>Temporal Vital Trend Forecasts (Ridge vs Persistence)</h2>
          <div className="risk-grid">
            {Object.entries(forecastData).map(([vital, info]) => (
              <article key={vital} className="risk-card">
                <strong>{vital.toUpperCase()}</strong>
                <small>{info.status}</small>
                {info.projections?.map((p) => (
                  <div key={p.days_ahead} className="meta-line">
                    +{p.days_ahead}d: <b>{p.predicted}</b> [{p.ci_low} – {p.ci_high}]
                  </div>
                ))}
              </article>
            ))}
          </div>
        </section>
      )}

      {twinHistory && (
        <section>
          <h2>Recent Twin Versions ({twinHistory.length})</h2>
          <pre>{JSON.stringify(twinHistory.slice(0, 5), null, 2)}</pre>
        </section>
      )}
    </>
  );
}
