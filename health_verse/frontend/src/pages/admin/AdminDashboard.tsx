import React from 'react';
import HospitalPanel from '../../features/hospital/HospitalPanel';

interface Props {
  tab: string;
  busy: boolean;
  call: <T = unknown>(path: string, opts?: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown }) => Promise<T | null>;
  onResult: (data: unknown) => void;
}

export default function AdminDashboard({ tab, busy, call, onResult }: Props) {
  return (
    <>
      <section>
        <p className="meta-line">
          <b>Hospital Administrator View:</b> Operational queues, staffing optimization, and aggregate metrics only (private patient medical records are blocked by RBAC).
        </p>
      </section>
      {tab === 'Smart Hospital' && <HospitalPanel busy={busy} call={call} onResult={onResult} />}
      {tab === 'Evaluation' && (
        <section>
          <h2>Operational &amp; Research Evaluation (E1–E7)</h2>
          <button disabled={busy} onClick={async () => onResult(await call('/metrics'))}>
            Load Experiment Metrics
          </button>
        </section>
      )}
    </>
  );
}
