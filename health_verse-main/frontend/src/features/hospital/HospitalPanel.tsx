import { useState } from 'react';
import type { RequestOptions } from '../../api/client';

type Result = Record<string, unknown>;
function entries(result: Result): React.ReactNode {
  return Object.entries(result).map(([key, value]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{value && typeof value === 'object' && !Array.isArray(value) ? <dl>{entries(value as Result)}</dl> : String(Array.isArray(value) ? value.join(', ') : value ?? 'Unavailable')}</dd></div>);
}

export default function HospitalPanel({ busy, call }: { busy: boolean; call: <T>(path: string, opts?: RequestOptions) => Promise<T | null>; onResult: (data: unknown) => void }) {
  const [result, setResult] = useState<Result | null>(null);
  const [arrivals, setArrivals] = useState(15);
  const [doctors, setDoctors] = useState(3);
  const [service, setService] = useState(12);
  return <section>
    <h2>Staffing and queue simulation</h2>
    <p className="muted">Compare staffing scenarios using simulated arrivals and consultation durations.</p>
    <form onSubmit={async (event) => {
      event.preventDefault();
      setResult(await call<Result>('/hospital/simulate', { method: 'POST', body: { arrivals, doctors, service } }));
    }}>
      <div className="form-row">
        <label>Arrivals per hour<input type="number" min={1} max={60} required value={arrivals} onChange={(e) => setArrivals(+e.target.value)} /></label>
        <label>Doctors<input type="number" min={1} max={10} required value={doctors} onChange={(e) => setDoctors(+e.target.value)} /></label>
        <label>Average service minutes<input type="number" min={1} max={60} required value={service} onChange={(e) => setService(+e.target.value)} /></label>
      </div>
      <button disabled={busy}>Compare queue policies</button>
      <button type="button" disabled={busy} onClick={async () => setResult(await call<Result>('/hospital/optimize', { method: 'POST', body: { arrivals, service } }))}>Estimate staffing</button>
    </form>
    {result && <dl className="result-list">{entries(result)}</dl>}
  </section>;
}
