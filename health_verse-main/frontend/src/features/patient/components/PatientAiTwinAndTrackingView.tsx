import { Activity, HeartPulse, RefreshCw, Send, SlidersHorizontal, Sparkles, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import BodyTwinMap from '../../../components/BodyTwinMap';
import { VitalSparkline } from '../../../components/Charts';
import { EmptyState, LoadingSection, StatusBadge } from '../../administration/components/AdminUI';
import type { PatientCall, PatientRecord, PatientTrendsResponse, PatientTwinOverview } from '../types';

const SUGGESTED_QUESTIONS = [
  'Explain my latest blood report in simple English.',
  'What does this report mean?',
  'Summarise my medical history.',
  'Explain the medical terms in my report.',
  'What health information is missing from my records?',
];

export function PatientAiAssistantView({ call }: { call: PatientCall }) {
  const [reports, setReports] = useState<PatientRecord[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState<{ answer: string; sources: Array<{ reportId: string; reportName: string; reportDate: string }>; limitations: string[] } | null>(null);
  const [compareRes, setCompareRes] = useState<{ comparisons: Array<{ test: string; unit: string; values: Array<{ reportName: string; date: string; value: unknown }> }>; limitations: string[] } | null>(null);
  const [history, setHistory] = useState<Array<{ id: string; question: string; created_at: string; response?: { answer?: string } }>>([]);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const [recs, hist] = await Promise.all([
      call<PatientRecord[]>('/patient/records'),
      call<typeof history>('/patient/ai/chat-history'),
    ]);
    if (recs) setReports(recs);
    if (hist) setHistory(hist);
  }, [call]);

  useEffect(() => { void load(); }, [load]);

  async function ask(qText: string) {
    if (!qText.trim()) return;
    setBusy(true);
    setCompareRes(null);
    const res = await call<typeof answer>('/patient/ai/ask', {
      method: 'POST',
      body: { question: qText.trim(), reportIds: selectedIds },
    });
    if (res) {
      setAnswer(res);
      setQuestion('');
      await load();
    }
    setBusy(false);
  }

  async function runCompare() {
    if (selectedIds.length < 2) return;
    setBusy(true);
    setAnswer(null);
    const res = await call<typeof compareRes>('/patient/ai/compare-reports', {
      method: 'POST',
      body: { reportIds: selectedIds },
    });
    if (res) setCompareRes(res);
    setBusy(false);
  }

  return (
    <div className="hv-two-col">
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3><Sparkles size={16} className="hv-inline-icon" /> AI Health Assistant (RAG)</h3>
            <p>Strictly grounded in your own uploaded &amp; doctor-shared medical reports</p>
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 12 }}>
          {SUGGESTED_QUESTIONS.map((q) => (
            <button key={q} type="button" className="hv-btn hv-btn-secondary hv-btn-xs" onClick={() => void ask(q)}>
              {q}
            </button>
          ))}
        </div>

        <form onSubmit={(e) => { e.preventDefault(); void ask(question); }} style={{ display: 'flex', gap: 8 }}>
          <input
            style={{ flex: 1 }}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a question about your reports or health history..."
            required
          />
          <button type="submit" className="hv-btn hv-btn-primary" disabled={busy}><Send size={14} /> Ask</button>
        </form>

        {busy && <LoadingSection label="Retrieving relevant excerpts from your records..." />}

        {answer && (
          <div style={{ marginTop: 16, padding: 14, borderRadius: 12, background: '#f8fafc', border: '1px solid #cbd5e1' }}>
            <p style={{ whiteSpace: 'pre-wrap', lineHeight: 1.6 }}>{answer.answer}</p>
            {answer.sources?.length > 0 && (
              <div style={{ marginTop: 10 }}>
                <strong style={{ fontSize: 12 }}>Sources Used:</strong>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 4 }}>
                  {answer.sources.map((s) => (
                    <span key={s.reportId} className="hv-badge hv-badge-info">{s.reportName} ({s.reportDate})</span>
                  ))}
                </div>
              </div>
            )}
            <small className="hv-muted" style={{ display: 'block', marginTop: 8 }}>{answer.limitations?.join(' ')}</small>
          </div>
        )}

        {compareRes && (
          <div style={{ marginTop: 16 }}>
            <h4>Report Comparison</h4>
            {compareRes.comparisons.length ? (
              <table className="hv-table">
                <thead><tr><th>Measurement</th><th>Timeline Values</th></tr></thead>
                <tbody>
                  {compareRes.comparisons.map((c) => (
                    <tr key={c.test}>
                      <td><strong>{c.test}</strong> <small>{c.unit}</small></td>
                      <td>{c.values.map((v) => `${v.date}: ${v.value}`).join(' → ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="hv-muted">No matching numeric lab measurements found across the selected reports.</p>}
            <small className="hv-muted">{compareRes.limitations?.join(' ')}</small>
          </div>
        )}
      </article>

      <div className="hv-stack-md">
        <article className="hv-card">
          <div className="hv-card-head">
            <div><h3>Select Reports for RAG / Comparison</h3><p>Check 2+ reports to compare values</p></div>
            <button type="button" className="hv-btn hv-btn-secondary hv-btn-xs" disabled={selectedIds.length < 2 || busy} onClick={() => void runCompare()}>
              Compare ({selectedIds.length})
            </button>
          </div>
          {reports.length ? (
            <div className="hv-stack-sm">
              {reports.map((r) => {
                const checked = selectedIds.includes(r.id);
                return (
                  <label key={r.id} style={{ display: 'flex', gap: 8, alignItems: 'center', padding: 8, border: '1px solid #e2e8f0', borderRadius: 8 }}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => setSelectedIds((prev) => checked ? prev.filter((x) => x !== r.id) : [...prev, r.id])}
                    />
                    <div>
                      <strong style={{ fontSize: 13 }}>{r.name}</strong>
                      <small className="hv-cell-sub">{r.category} &bull; {(r.report_date || r.uploaded_at).slice(0, 10)}</small>
                    </div>
                  </label>
                );
              })}
            </div>
          ) : <EmptyState title="No reports uploaded" description="Upload a medical report first to ask AI questions about it." />}
        </article>

        <article className="hv-card">
          <div className="hv-card-head"><div><h3>Previous Conversations</h3></div></div>
          {history.length ? (
            <div className="hv-stack-sm">
              {history.slice(0, 6).map((h) => (
                <div key={h.id} style={{ padding: 8, borderRadius: 8, background: '#f8fafc', fontSize: 12.5 }}>
                  <strong>{h.question}</strong>
                  <small className="hv-cell-sub">{h.created_at.slice(0, 10)}</small>
                </div>
              ))}
            </div>
          ) : <p className="hv-muted">No chat history yet.</p>}
        </article>
      </div>
    </div>
  );
}

export function PatientHealthTwinView({ call }: { call: PatientCall }) {
  const [ov, setOv] = useState<PatientTwinOverview | null>(null);
  const [trends, setTrends] = useState<PatientTrendsResponse | null>(null);
  const [period, setPeriod] = useState('all');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (refresh = false) => {
    setLoading(true);
    const [twinRes, trendRes] = await Promise.all([
      call<PatientTwinOverview>(refresh ? '/patient/healthtwin/refresh' : '/patient/healthtwin', refresh ? { method: 'POST' } : {}),
      call<PatientTrendsResponse>(`/patient/healthtwin/trends?period=${encodeURIComponent(period)}`),
    ]);
    if (twinRes) setOv(twinRes);
    if (trendRes) setTrends(trendRes);
    setLoading(false);
  }, [call, period]);

  useEffect(() => { void load(false); }, [load]);

  if (loading && !ov) return <LoadingSection label="Loading your HealthTwin Digital Twin..." />;
  if (!ov) return <EmptyState title="HealthTwin unavailable" description="Could not load HealthTwin state." />;

  return (
    <div className="hv-stack-md">
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3><HeartPulse size={16} className="hv-inline-icon" /> Interactive HealthTwin Digital Twin</h3>
            <p>Last updated: {ov.twin.as_of ? new Date(ov.twin.as_of).toLocaleString() : 'Current'} &bull; Completeness: {ov.completeness.completeness_pct}%</p>
          </div>
          <button type="button" className="hv-btn hv-btn-secondary hv-btn-sm" onClick={() => void load(true)}>
            <RefreshCw size={14} /> Refresh Twin
          </button>
        </div>
        <BodyTwinMap state={ov.twin.state || {}} />
      </article>

      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head"><div><h3>Data Completeness</h3><p>Tracks which records power your HealthTwin</p></div></div>
          <table className="hv-table">
            <thead><tr><th>Health Data Source</th><th>Status</th></tr></thead>
            <tbody>
              {ov.completeness.items.map((item) => (
                <tr key={item.item}>
                  <td>{item.item}</td>
                  <td><StatusBadge status={item.available ? 'active' : 'pending'} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </article>

        <article className="hv-card">
          <div className="hv-card-head"><div><h3>Risk Insights &amp; Uncertainty</h3><p>Calibrated estimates are not a confirmed medical diagnosis</p></div></div>
          <div className="hv-stack-sm">
            {Object.entries(ov.risks || {}).map(([name, info]) => (
              <div key={name} style={{ padding: 10, border: '1px solid #e2e8f0', borderRadius: 10 }}>
                <strong style={{ textTransform: 'capitalize' }}>{name.replace('_', ' ')}</strong>
                <div style={{ fontSize: 13, marginTop: 4 }}>
                  {info.probability_5y != null ? `Estimated 5-year risk: ${(Number(info.probability_5y) * 100).toFixed(1)}%` : String(info.status || 'Insufficient data')}
                </div>
                {Boolean(info.model) && <small className="hv-muted">Model: {String(info.model)}</small>}
              </div>
            ))}
          </div>
        </article>
      </div>

      <article className="hv-card">
        <div className="hv-card-head">
          <div><h3>Health Trends Over Time</h3><p>Select time range across recorded vitals and verified labs</p></div>
          <div style={{ display: 'flex', gap: 6 }}>
            {['7d', '30d', '3m', '6m', '1y', 'all'].map((p) => (
              <button key={p} type="button" className={`hv-btn hv-btn-xs ${period === p ? 'hv-btn-primary' : 'hv-btn-secondary'}`} onClick={() => setPeriod(p)}>
                {p.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
        {trends?.forecasts ? (
          <div className="risk-grid">
            {Object.entries(trends.forecasts).map(([k, info]) => <VitalSparkline key={k} label={k} info={info} />)}
          </div>
        ) : <p className="hv-muted">No trends available yet.</p>}
      </article>
    </div>
  );
}

export function PatientLifestyleSimulatorView({ call }: { call: PatientCall }) {
  const [dailySteps, setDailySteps] = useState(8000);
  const [sleepHours, setSleepHours] = useState(7.5);
  const [exerciseFreq, setExerciseFreq] = useState('regular');
  const [dietQuality, setDietQuality] = useState('balanced');
  const [smokingStatus, setSmokingStatus] = useState('never');
  const [alcoholUnits, setAlcoholUnits] = useState(0);
  const [weightGoal, setWeightGoal] = useState(70);
  const [simResult, setSimResult] = useState<{
    baseline_state: Record<string, number | null>;
    simulated_state: Record<string, number | null>;
    assumptions: string[];
  } | null>(null);
  const [scenarios, setScenarios] = useState<Array<{ id: string; name: string; created_at: string }>>([]);
  const [scenarioName, setScenarioName] = useState('');

  const load = useCallback(async () => {
    const [prof, list] = await Promise.all([
      call<Record<string, unknown>>('/patient/lifestyle/profile'),
      call<typeof scenarios>('/patient/lifestyle/scenarios'),
    ]);
    if (prof) {
      setDailySteps(Number(prof.daily_steps ?? 5000));
      setSleepHours(Number(prof.sleep_hours ?? 7));
      setExerciseFreq(String(prof.exercise_frequency || 'moderate'));
      setDietQuality(String(prof.diet_quality || 'balanced'));
      setSmokingStatus(String(prof.smoking_status || 'never'));
      setAlcoholUnits(Number(prof.alcohol_units_week ?? 0));
      setWeightGoal(Number(prof.weight_goal_kg ?? 70));
    }
    if (list) setScenarios(list);
  }, [call]);

  useEffect(() => { void load(); }, [load]);

  async function runSim(ev: FormEvent) {
    ev.preventDefault();
    const res = await call<typeof simResult>('/patient/lifestyle/simulate', {
      method: 'POST',
      body: {
        daily_steps: dailySteps,
        sleep_hours: sleepHours,
        exercise_frequency: exerciseFreq,
        diet_quality: dietQuality,
        smoking_status: smokingStatus,
        alcohol_units_week: alcoholUnits,
        weight_goal_kg: weightGoal,
      },
    });
    if (res) setSimResult(res);
  }

  return (
    <div className="hv-two-col">
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3><SlidersHorizontal size={16} className="hv-inline-icon" /> Lifestyle What-if Simulator</h3>
            <p>Explore hypothetical lifestyle adjustments without changing your clinical record</p>
          </div>
        </div>
        <form onSubmit={runSim} className="hv-form-grid">
          <label>Daily Steps ({dailySteps})<input type="range" min={1000} max={20000} step={500} value={dailySteps} onChange={(e) => setDailySteps(Number(e.target.value))} /></label>
          <label>Sleep Hours ({sleepHours}h)<input type="range" min={4} max={11} step={0.5} value={sleepHours} onChange={(e) => setSleepHours(Number(e.target.value))} /></label>
          <label>Exercise Frequency<select value={exerciseFreq} onChange={(e) => setExerciseFreq(e.target.value)}><option value="low">Low</option><option value="moderate">Moderate</option><option value="regular">Regular (4-5d/wk)</option></select></label>
          <label>Dietary Habit<select value={dietQuality} onChange={(e) => setDietQuality(e.target.value)}><option value="balanced">Balanced</option><option value="mediterranean">Heart-Healthy / Mediterranean</option><option value="high_fiber">High Fiber / Low Sugar</option><option value="high_sodium">High Sodium / Processed</option></select></label>
          <label>Smoking Status<select value={smokingStatus} onChange={(e) => setSmokingStatus(e.target.value)}><option value="never">Never</option><option value="former">Former</option><option value="current">Current</option></select></label>
          <label>Target Weight (kg)<input type="number" min={30} max={220} value={weightGoal} onChange={(e) => setWeightGoal(Number(e.target.value))} /></label>
          <div className="hv-col-span-2" style={{ display: 'flex', gap: 8 }}>
            <button type="submit" className="hv-btn hv-btn-primary">Run What-if Simulation</button>
            <button type="button" className="hv-btn hv-btn-secondary" onClick={() => void load()}>Restore Baseline</button>
          </div>
        </form>
      </article>

      <div className="hv-stack-md">
        <article className="hv-card">
          <div className="hv-card-head"><div><h3>Scenario Comparison</h3><p>Baseline vs What-if HealthTwin estimates</p></div></div>
          {simResult ? (
            <>
              <table className="hv-table">
                <thead><tr><th>Metric</th><th>Current Baseline</th><th>What-if Scenario</th></tr></thead>
                <tbody>
                  <tr><td>Systolic BP (mmHg)</td><td>{simResult.baseline_state.sbp ?? '—'}</td><td>{simResult.simulated_state.sbp ?? '—'}</td></tr>
                  <tr><td>BMI (kg/m2)</td><td>{simResult.baseline_state.bmi ?? '—'}</td><td>{simResult.simulated_state.bmi ?? '—'}</td></tr>
                  <tr><td>Smoking Indicator</td><td>{simResult.baseline_state.smoking ?? 0}</td><td>{simResult.simulated_state.smoking ?? 0}</td></tr>
                </tbody>
              </table>
              <small className="hv-muted" style={{ display: 'block', marginTop: 8 }}>{simResult.assumptions.join(' ')}</small>
              <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
                <input value={scenarioName} onChange={(e) => setScenarioName(e.target.value)} placeholder="Scenario title..." />
                <button type="button" className="hv-btn hv-btn-secondary hv-btn-sm" onClick={async () => {
                  await call('/patient/lifestyle/scenarios', {
                    method: 'POST',
                    body: { name: scenarioName || 'My What-if Scenario', scenario: { daily_steps: dailySteps, sleep_hours: sleepHours, exercise_frequency: exerciseFreq, diet_quality: dietQuality }, result: simResult },
                  });
                  setScenarioName('');
                  await load();
                }}>Save</button>
              </div>
            </>
          ) : <EmptyState title="Run a simulation" description="Adjust lifestyle sliders and click Run What-if Simulation." />}
        </article>

        <article className="hv-card">
          <div className="hv-card-head"><div><h3>Saved Scenarios</h3></div></div>
          {scenarios.length ? scenarios.map((s) => (
            <div key={s.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '6px 0', borderBottom: '1px solid #f1f5f9' }}>
              <span><strong>{s.name}</strong> <small className="hv-muted">({s.created_at.slice(0, 10)})</small></span>
              <button type="button" className="hv-btn hv-btn-ghost hv-btn-xs" onClick={async () => {
                await call(`/patient/lifestyle/scenarios/${encodeURIComponent(s.id)}`, { method: 'DELETE' });
                await load();
              }}><Trash2 size={13} /></button>
            </div>
          )) : <p className="hv-muted">No saved scenarios yet.</p>}
        </article>
      </div>
    </div>
  );
}

const TRACK_OPTIONS = [
  ['8480-6', 'Systolic Blood Pressure', 'mmHg'],
  ['8462-4', 'Diastolic Blood Pressure', 'mmHg'],
  ['2339-0', 'Blood Glucose', 'mg/dL'],
  ['29463-7', 'Weight', 'kg'],
  ['8867-4', 'Heart Rate', 'bpm'],
  ['2708-6', 'Oxygen Saturation', '%'],
  ['8310-5', 'Temperature', 'degC'],
  ['4548-4', 'HbA1c', '%'],
] as const;

export function PatientHealthTrackingView({ call }: { call: PatientCall }) {
  const [rows, setRows] = useState<Array<{ id?: string; CODE: string; DESCRIPTION?: string; VALUE: number; UNITS?: string; DATE: string; source?: string; notes?: string }>>([]);
  const [code, setCode] = useState<string>(TRACK_OPTIONS[0][0]);
  const [value, setValue] = useState('');
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    const res = await call<typeof rows>('/patient/health-tracking');
    if (res) setRows(res);
    setLoading(false);
  }, [call]);

  useEffect(() => { void load(); }, [load]);

  async function submitReading(ev: FormEvent) {
    ev.preventDefault();
    const meta = TRACK_OPTIONS.find((t) => t[0] === code) || TRACK_OPTIONS[0];
    const res = await call('/patient/health-tracking', {
      method: 'POST',
      body: { code, value: Number(value), unit: meta[2], notes },
    });
    if (res) {
      setValue('');
      setNotes('');
      await load();
    }
  }

  return (
    <div className="hv-two-col">
      <article className="hv-card">
        <div className="hv-card-head"><div><h3><Activity size={16} className="hv-inline-icon" /> Record Health Measurement</h3><p>Automatically syncs with your HealthTwin snapshot</p></div></div>
        <form onSubmit={submitReading} className="hv-form-grid">
          <label className="hv-col-span-2">Measurement Type<select value={code} onChange={(e) => setCode(e.target.value)}>{TRACK_OPTIONS.map(([c, lbl, u]) => <option key={c} value={c}>{lbl} ({u})</option>)}</select></label>
          <label className="hv-col-span-2">Reading Value<input type="number" step="any" required value={value} onChange={(e) => setValue(e.target.value)} /></label>
          <label className="hv-col-span-2">Notes (optional)<input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Morning fasting, post-walk..." /></label>
          <div className="hv-col-span-2"><button type="submit" className="hv-btn hv-btn-primary">Save Measurement</button></div>
        </form>
      </article>

      <article className="hv-card">
        <div className="hv-card-head"><div><h3>Measurement History</h3><p>Doctor-recorded clinical measurements remain read-only</p></div></div>
        {loading ? <LoadingSection label="Loading measurements..." /> : rows.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead><tr><th>Measurement</th><th>Value</th><th>Date</th><th>Source</th><th>Action</th></tr></thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={r.id || i}>
                    <td><strong>{r.DESCRIPTION || r.CODE}</strong></td>
                    <td>{r.VALUE} {r.UNITS || ''}</td>
                    <td>{String(r.DATE).slice(0, 10)}</td>
                    <td><StatusBadge status={r.source === 'doctor_recorded' ? 'verified' : 'active'} /></td>
                    <td>
                      {r.source === 'patient_entered' && r.id ? (
                        <button type="button" className="hv-btn hv-btn-ghost hv-btn-xs" onClick={async () => {
                          await call(`/patient/health-tracking/${encodeURIComponent(r.id!)}`, { method: 'DELETE' });
                          await load();
                        }}><Trash2 size={13} /></button>
                      ) : <small className="hv-muted">Doctor locked</small>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <EmptyState title="No readings yet" description="Add your first blood pressure, glucose, or weight measurement." />}
      </article>
    </div>
  );
}
