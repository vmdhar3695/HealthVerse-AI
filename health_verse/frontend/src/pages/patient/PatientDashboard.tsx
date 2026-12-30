import React from 'react';
import PrivacyPanel from '../../features/auth/PrivacyPanel';
import PassportPanel from '../../features/health-passport/PassportPanel';
import HealthTwinPanel from '../../features/healthtwin/HealthTwinPanel';
import HospitalPanel from '../../features/hospital/HospitalPanel';
import RuralPanel from '../../features/rural-health/RuralPanel';
import type { PatientSummary } from '../../types';

interface Props {
  tab: string;
  pid: string;
  setPid: (id: string) => void;
  patients: PatientSummary[];
  busy: boolean;
  call: <T = unknown>(path: string, opts?: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown; form?: boolean }) => Promise<T | null>;
  onResult: (data: unknown) => void;
}

export default function PatientDashboard({ tab, pid, setPid, patients, busy, call, onResult }: Props) {
  return (
    <>
      {['HealthTwin', 'Health Passport', 'Privacy & Consent'].includes(tab) && (
        <section>
          <label>
            Synthetic Patient ID
            <select value={pid} onChange={(e) => { setPid(e.target.value); onResult(null); }}>
              {patients.map((p) => (
                <option key={p.Id} value={p.Id}>
                  {p.Id.slice(0, 8)} · {p.GENDER} · {String(p.BIRTHDATE).slice(0, 10)}
                </option>
              ))}
            </select>
          </label>
        </section>
      )}
      {tab === 'HealthTwin' && <HealthTwinPanel pid={pid} busy={busy} call={call} />}
      {tab === 'Health Passport' && <PassportPanel pid={pid} busy={busy} call={call} onResult={onResult} />}
      {tab === 'Rural Healthcare' && <RuralPanel busy={busy} call={call} onResult={onResult} />}
      {tab === 'Smart Hospital' && <HospitalPanel busy={busy} call={call} onResult={onResult} />}
      {tab === 'Privacy & Consent' && <PrivacyPanel pid={pid} busy={busy} call={call} onResult={onResult} />}
      {tab === 'Evaluation' && (
        <section>
          <h2>Phase 2 Research Experiments (E1–E7)</h2>
          <button disabled={busy} onClick={async () => onResult(await call('/metrics'))}>
            Load All Experiment Metrics
          </button>
        </section>
      )}
    </>
  );
}
