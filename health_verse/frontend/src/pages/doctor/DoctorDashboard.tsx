import React from 'react';
import PassportPanel from '../../features/health-passport/PassportPanel';
import HealthTwinPanel from '../../features/healthtwin/HealthTwinPanel';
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

export default function DoctorDashboard({ tab, pid, setPid, patients, busy, call, onResult }: Props) {
  return (
    <>
      <section>
        <p className="meta-line">
          <b>Doctor Clinician View:</b> Explicit patient consent is enforced on every HealthTwin and Health Passport request.
        </p>
        <label>
          Patient Record
          <select value={pid} onChange={(e) => { setPid(e.target.value); onResult(null); }}>
            {patients.map((p) => (
              <option key={p.Id} value={p.Id}>
                {p.Id.slice(0, 8)} · {p.GENDER} · {String(p.BIRTHDATE).slice(0, 10)}
              </option>
            ))}
          </select>
        </label>
      </section>
      {tab === 'HealthTwin' && <HealthTwinPanel pid={pid} busy={busy} call={call} />}
      {tab === 'Health Passport' && <PassportPanel pid={pid} busy={busy} call={call} onResult={onResult} />}
    </>
  );
}
