import React from 'react';
import PrivacyPanel from '../../features/auth/PrivacyPanel';
import EvaluationPanel from '../../features/evaluation/EvaluationPanel';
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

export default function PatientDashboard({ tab, pid, busy, call, onResult }: Props) {
  return (
    <>
      {tab === 'HealthTwin' && <HealthTwinPanel key={pid} pid={pid} busy={busy} call={call} />}
      {tab === 'Health Passport' && <PassportPanel key={pid} pid={pid} busy={busy} canVerify={false} call={call} onResult={onResult} />}
      {tab === 'Rural Healthcare' && <RuralPanel busy={busy} call={call} onResult={onResult} />}
      {tab === 'Smart Hospital' && <HospitalPanel busy={busy} call={call} onResult={onResult} />}
      {tab === 'Privacy & Consent' && <PrivacyPanel pid={pid} busy={busy} call={call} onResult={onResult} />}
      {tab === 'Evaluation' && <EvaluationPanel busy={busy} call={call} />}
    </>
  );
}
