import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api';
const SWAGGER_URL = import.meta.env.VITE_SWAGGER_URL || 'http://127.0.0.1:8000/docs';
const REDOC_URL = import.meta.env.VITE_REDOC_URL || 'http://127.0.0.1:8000/redoc';
const DEFAULT_LAT = import.meta.env.VITE_DEFAULT_LAT || '16.3067';
const DEFAULT_LON = import.meta.env.VITE_DEFAULT_LON || '80.4365';

const TABS = ['HealthTwin', 'Health Passport', 'Rural Healthcare', 'Smart Hospital', 'Evaluation'];
const CATEGORIES = ['hospital', 'health_center', 'clinic', 'pharmacy', 'diagnostic_center', 'blood_bank', 'doctors', 'all'];
const STAGES = ['Triage', 'CheckPatientType', 'MedicalRecord4', 'CheckBloodPressure', 'Fill_Information', 'MedicalRecord1', 'MedicalRecord2', 'MedicalRecord3'];

function App() {
  const [tab, setTab] = useState('HealthTwin');
  const [health, setHealth] = useState(null);
  const [patients, setPatients] = useState([]);
  const [pid, setPid] = useState('');
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  // Rural Healthcare
  const [lat, setLat] = useState(DEFAULT_LAT);
  const [lon, setLon] = useState(DEFAULT_LON);
  const [cat, setCat] = useState('hospital');
  const [namedOnly, setNamedOnly] = useState(false);
  const [schemeState, setSchemeState] = useState('');

  // Passport / RAG
  const [question, setQuestion] = useState('');
  const [file, setFile] = useState(null);

  // Smart Hospital
  const [stage, setStage] = useState('Triage');
  const [patientType, setPatientType] = useState(1);
  const [queue, setQueue] = useState(3);
  const [doctors, setDoctors] = useState(3);
  const [arrivals, setArrivals] = useState(12);
  const [service, setService] = useState(12);

  async function call(path, body, form = false) {
    setBusy(true);
    setError('');
    try {
      const r = await fetch(
        API_BASE + path,
        body
          ? {
              method: 'POST',
              headers: form ? {} : { 'Content-Type': 'application/json' },
              body: form ? body : JSON.stringify(body),
            }
          : undefined
      );
      const j = await r.json();
      if (!r.ok) throw Error(JSON.stringify(j.detail || j));
      setResult(j);
      return j;
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    fetch(API_BASE + '/health')
      .then((r) => r.json())
      .then(setHealth)
      .catch(() => setHealth({ status: 'offline' }));

    fetch(API_BASE + '/patients')
      .then((r) => r.json())
      .then((x) => {
        if (Array.isArray(x)) {
          setPatients(x);
          setPid(x[0]?.Id || '');
        }
      })
      .catch((e) => setError(e.message));
  }, []);

  return (
    <div className="layout">
      <aside>
        <h2>
          HealthVerse<span> AI</span>
        </h2>
        <small>RESEARCH WORKSPACE</small>
        {TABS.map((x) => (
          <button
            className={tab === x ? 'active' : ''}
            key={x}
            onClick={() => {
              setTab(x);
              setResult(null);
              setError('');
            }}
          >
            {x}
          </button>
        ))}

        <div className="sidebar-links">
          <small>API &amp; DOCS</small>
          <a className="nav-link" href={SWAGGER_URL} target="_blank" rel="noreferrer">
            Swagger UI (/docs) ↗
          </a>
          <a className="nav-link" href={REDOC_URL} target="_blank" rel="noreferrer">
            ReDoc (/redoc) ↗
          </a>
        </div>
      </aside>

      <main>
        <header>
          <div>
            <small>CSM-A05 / B.Tech Major Project</small>
            <h1>{tab}</h1>
          </div>
          <div className="header-actions">
            <span className={`pill ${health?.status === 'ok' ? 'ok' : 'warn'}`}>
              {health?.status === 'ok'
                ? `MongoDB: ${health.database} (${health.collections_count} cols)`
                : 'API Offline'}
            </span>
            <a className="btn-link" href={SWAGGER_URL} target="_blank" rel="noreferrer">
              Open Swagger Docs ↗
            </a>
            <b className="tag">Synthetic Demo</b>
          </div>
        </header>

        <p className="notice">
          Research prototype only (decision support). Do not upload real patient information or use outputs for clinical diagnosis or prescribing.
        </p>

        {['HealthTwin', 'Health Passport'].includes(tab) && (
          <section>
            <label>
              Demo patient
              <select
                value={pid}
                onChange={(e) => {
                  setPid(e.target.value);
                  setResult(null);
                }}
              >
                {patients.map((p) => (
                  <option key={p.Id} value={p.Id}>
                    {p.Id.slice(0, 8)} · {p.GENDER} · {String(p.BIRTHDATE).slice(0, 10)}
                  </option>
                ))}
              </select>
            </label>
          </section>
        )}

        {tab === 'HealthTwin' && (
          <section>
            <h2>Longitudinal Patient Digital State &amp; Calibrated Risk</h2>
            <p>Latest recorded vitals/labs, 5-year longitudinal features, SHAP drivers, and abstention gates.</p>
            <button disabled={!pid || busy} onClick={() => call('/twin/' + pid)}>
              Refresh HealthTwin
            </button>

            {result?.risks && (
              <>
                <h3>5-Year Incident Risk Predictions (Experimental)</h3>
                <div className="risk-grid">
                  {Object.entries(result.risks).map(([disease, info]) => (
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
                      {info.ood_features?.length > 0 && (
                        <div className="warn-text">Out-of-range features: {info.ood_features.join(', ')}</div>
                      )}
                      {info.top_drivers?.length > 0 && (
                        <ul className="drivers">
                          {info.top_drivers.map((d) => (
                            <li key={d.feature}>
                              <span>{d.feature} ({d.value ?? 'imputed'})</span>
                              <span className={d.contribution >= 0 ? 'pos' : 'neg'}>
                                {d.contribution >= 0 ? '+' : ''}
                                {d.contribution}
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

            {result?.state && (
              <>
                <h3>Current Clinical &amp; Longitudinal State</h3>
                <div className="tiles">
                  {Object.entries(result.state).map(([k, v]) => (
                    <article key={k}>
                      <small>{k}</small>
                      <h2>{v == null ? 'Unavailable' : Number(v).toFixed(2).replace(/\.00$/, '')}</h2>
                    </article>
                  ))}
                </div>
              </>
            )}
          </section>
        )}

        {tab === 'Health Passport' && (
          <section>
            <h2>Medical Timeline &amp; Extractive Evidence Search</h2>
            <button disabled={!pid || busy} onClick={() => call('/passport/' + pid)}>
              Load EHR Records
            </button>
            <hr />
            <input type="file" accept="application/pdf" onChange={(e) => setFile(e.target.files[0])} />
            <button
              disabled={!file || !pid || busy}
              onClick={() => {
                const f = new FormData();
                f.append('file', file);
                call('/documents/' + pid, f, true);
              }}
            >
              Upload Synthetic PDF
            </button>
            <hr />
            <input
              value={question}
              placeholder="Ask about uploaded PDF evidence"
              onChange={(e) => setQuestion(e.target.value)}
            />
            <button disabled={!question || !pid || busy} onClick={() => call('/rag/' + pid, { question })}>
              Search Evidence
            </button>
          </section>
        )}

        {tab === 'Rural Healthcare' && (
          <section>
            <h2>Nearby Facilities &amp; Government Schemes</h2>
            <div className="form-row">
              <label>
                Latitude
                <input value={lat} onChange={(e) => setLat(e.target.value)} />
              </label>
              <label>
                Longitude
                <input value={lon} onChange={(e) => setLon(e.target.value)} />
              </label>
              <label>
                Category
                <select value={cat} onChange={(e) => setCat(e.target.value)}>
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <input type="checkbox" checked={namedOnly} onChange={(e) => setNamedOnly(e.target.checked)} /> Named only
              </label>
            </div>
            <button
              disabled={busy}
              onClick={() =>
                call(
                  `/facilities?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}&category=${encodeURIComponent(cat)}&named_only=${namedOnly}`
                )
              }
            >
              Find Facilities
            </button>
            <label>
              Scheme state filter
              <input
                value={schemeState}
                placeholder="e.g. Andhra Pradesh"
                onChange={(e) => setSchemeState(e.target.value)}
              />
            </label>
            <button
              disabled={busy}
              onClick={() =>
                call('/schemes' + (schemeState ? `?state=${encodeURIComponent(schemeState)}` : ''))
              }
            >
              Browse Schemes
            </button>

            {Array.isArray(result) &&
              result.map((r, i) => (
                <article key={i}>
                  <b>{r.properties?.name || r.scheme_name || 'Unnamed facility'}</b>
                  <p>
                    {r.distance_m != null
                      ? `${(r.distance_m / 1000).toFixed(2)} km straight-line distance · ${r.properties?.cleaned_category}`
                      : `${r.scheme_level || ''} · ${r.applicable_states || ''} — ${r.eligibility || ''}`}
                  </p>
                  {r.location && (
                    <a
                      target="_blank"
                      rel="noreferrer"
                      href={`https://www.openstreetmap.org/?mlat=${r.location.coordinates[1]}&mlon=${r.location.coordinates[0]}#map=16/${r.location.coordinates[1]}/${r.location.coordinates[0]}`}
                    >
                      View on OpenStreetMap ↗
                    </a>
                  )}
                </article>
              ))}
          </section>
        )}

        {tab === 'Smart Hospital' && (
          <section>
            <h2>Stage Duration &amp; Queue Simulation</h2>
            <div className="form-row">
              <label>
                Stage
                <select value={stage} onChange={(e) => setStage(e.target.value)}>
                  {STAGES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Patient type (1–4)
                <input type="number" min={1} max={4} value={patientType} onChange={(e) => setPatientType(+e.target.value)} />
              </label>
              <label>
                Queue count
                <input type="number" min={0} max={100} value={queue} onChange={(e) => setQueue(+e.target.value)} />
              </label>
            </div>
            <button disabled={busy} onClick={() => call('/hospital/predict', { stage, patient_type: patientType, queue })}>
              Estimate Stage Duration
            </button>
            <hr />
            <div className="form-row">
              {[
                ['Arrivals / hr', arrivals, setArrivals],
                ['Doctors', doctors, setDoctors],
                ['Mean service (min)', service, setService],
              ].map(([n, v, s]) => (
                <label key={n}>
                  {n}
                  <input type="number" value={v} onChange={(e) => s(+e.target.value)} />
                </label>
              ))}
            </div>
            <button disabled={busy} onClick={() => call('/hospital/simulate', { arrivals, doctors, service })}>
              Compare FIFO vs Priority Triage
            </button>
          </section>
        )}

        {tab === 'Evaluation' && (
          <section>
            <h2>Held-Out Patient-Grouped Model Metrics</h2>
            <button disabled={busy} onClick={() => call('/metrics')}>
              Load Evaluation Results
            </button>
          </section>
        )}

        {busy && <p>Processing…</p>}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {result && !Array.isArray(result) && (
          <section>
            <h2>Raw JSON Response</h2>
            <pre>{JSON.stringify(result, null, 2)}</pre>
          </section>
        )}
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')).render(<App />);
