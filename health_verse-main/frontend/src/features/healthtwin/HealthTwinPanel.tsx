import { useEffect, useState } from 'react';
import { Activity, History } from 'lucide-react';
import BodyTwinMap from '../../components/BodyTwinMap';
import { VitalSparkline } from '../../components/Charts';
import type { TwinResponse, VitalForecast } from '../../types';
import type { RequestOptions } from '../../api/client';

const measurements = [
  ['8480-6', 'Systolic pressure', 'mmHg', 40, 300],
  ['8462-4', 'Diastolic pressure', 'mmHg', 20, 200],
  ['8867-4', 'Heart rate', 'bpm', 20, 300],
  ['39156-5', 'Body mass index', 'kg/m²', 8, 100],
  ['2339-0', 'Blood glucose', 'mg/dL', 10, 1000],
  ['4548-4', 'HbA1c', '%', 1, 30],
  ['2708-6', 'Oxygen saturation', '%', 1, 100],
  ['29463-7', 'Weight', 'kg', 1, 500],
] as const;

export default function HealthTwinPanel({ pid, busy, call, canRecord = true }: {
  pid: string; busy: boolean; canRecord?: boolean; call: <T>(path: string, opts?: RequestOptions) => Promise<T | null>;
}) {
  const [twin, setTwin] = useState<TwinResponse | null>(null);
  const [trends, setTrends] = useState<Record<string, VitalForecast> | null>(null);
  const [versions, setVersions] = useState<TwinResponse[] | null>(null);
  const [code, setCode] = useState<string>(measurements[0][0]);
  const [reading, setReading] = useState('');
  const [message, setMessage] = useState('');
  const [, , unit, min, max] = measurements.find((item) => item[0] === code) || measurements[0];

  useEffect(() => {
    let active = true;
    if (pid) void call<TwinResponse>('/twin/' + encodeURIComponent(pid)).then((data) => { if (active && data) setTwin(data); });
    return () => { active = false; };
  }, [pid, call]);

  return <>
    <section className="twin-section">
      <div className="section-heading"><div><h2><Activity size={23} /> Health snapshot</h2><p className="muted">Select a body system to explore the measurements in this record.</p></div>
        <button className="subtle" disabled={!pid || busy} onClick={async () => {
          const data = await call<TwinResponse>('/twin/' + encodeURIComponent(pid));
          if (data) setTwin(data);
        }}>Refresh snapshot</button></div>
      <BodyTwinMap state={twin?.state || {}} />
    </section>
    {canRecord && <section>
      <h2>Add a measurement</h2>
      <form className="care-form" onSubmit={async (event) => {
        event.preventDefault();
        const data = await call<{ updated_twin?: TwinResponse }>('/observations', { method: 'POST', body: { patient_id: pid, code, value: Number(reading), units: unit } });
        if (data?.updated_twin) { setTwin(data.updated_twin); setReading(''); setMessage('Measurement recorded.'); }
      }}>
        <label>Measurement<select value={code} onChange={(event) => { setCode(event.target.value); setReading(''); }}>{measurements.map(([id, label, units]) => <option key={id} value={id}>{label} ({units})</option>)}</select></label>
        <label>Reading in {unit}<input type="number" required min={min} max={max} step="any" value={reading} onChange={(event) => setReading(event.target.value)} /></label>
        <button disabled={!pid || busy}>Save measurement</button>
      </form>{message && <p role="status" className="success-note">{message}</p>}
    </section>}
    <section>
      <h2><History size={22} /> Trends and history</h2>
      <button disabled={!pid || busy} onClick={async () => {
        const data = await call<{ forecasts: Record<string, VitalForecast> }>('/twin/' + encodeURIComponent(pid) + '/forecast');
        if (data) setTrends(data.forecasts);
      }}>View measurements over time</button>
      <button className="subtle" disabled={!pid || busy} onClick={async () => {
        const data = await call<TwinResponse[]>('/twin/' + encodeURIComponent(pid) + '/history');
        if (data) setVersions(data);
      }}>Show past snapshots</button>
      {trends && <div className="risk-grid">{Object.entries(trends).map(([key, info]) => <VitalSparkline key={key} label={key} info={info} />)}</div>}
      {versions && <ul>{versions.map((version) => <li key={version.version}>Snapshot from {new Date(version.as_of).toLocaleString()}</li>)}</ul>}
    </section>
  </>;
}
