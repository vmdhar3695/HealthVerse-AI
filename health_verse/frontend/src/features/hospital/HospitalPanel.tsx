import React, { useState } from 'react';
import type { QueueBoard } from '../../types';

const STAGES = ['Triage', 'CheckPatientType', 'MedicalRecord4', 'CheckBloodPressure', 'Fill_Information', 'MedicalRecord1', 'MedicalRecord2', 'MedicalRecord3'];

interface Props {
  busy: boolean;
  call: <T = unknown>(path: string, opts?: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown }) => Promise<T | null>;
  onResult: (data: unknown) => void;
}

export default function HospitalPanel({ busy, call, onResult }: Props) {
  const [stage, setStage] = useState('Triage');
  const [patientType, setPatientType] = useState(1);
  const [queue, setQueue] = useState(3);
  const [acuity, setAcuity] = useState<'routine' | 'urgent' | 'emergency'>('routine');
  const [doctors, setDoctors] = useState(3);
  const [arrivals, setArrivals] = useState(15);
  const [service, setService] = useState(12);
  const [queueBoard, setQueueBoard] = useState<QueueBoard | null>(null);

  return (
    <section>
      <h2>Live Queue Tokens, Duration ML &amp; Resource Optimization</h2>
      <div className="form-row">
        <label>
          Stage
          <select value={stage} onChange={(e) => setStage(e.target.value)}>
            {STAGES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <label>Patient type<input type="number" min={1} max={4} value={patientType} onChange={(e) => setPatientType(+e.target.value)} /></label>
        <label>
          Staff-assigned acuity
          <select value={acuity} onChange={(e) => setAcuity(e.target.value as 'routine' | 'urgent' | 'emergency')}>
            <option value="routine">Routine</option>
            <option value="urgent">Urgent</option>
            <option value="emergency">Emergency</option>
          </select>
        </label>
        <label>Queue ahead<input type="number" min={0} max={100} value={queue} onChange={(e) => setQueue(+e.target.value)} /></label>
      </div>
      <button disabled={busy} onClick={async () => onResult(await call('/hospital/predict', { method: 'POST', body: { stage, patient_type: patientType, queue } }))}>
        Predict Stage Duration
      </button>
      <button
        disabled={busy}
        onClick={async () => {
          await call('/hospital/queue/join', { method: 'POST', body: { stage, patient_type: patientType, acuity } });
          const qb = await call<QueueBoard>('/hospital/queue/status');
          if (qb) setQueueBoard(qb);
        }}
      >
        Issue Queue Token
      </button>
      <button disabled={busy} onClick={async () => setQueueBoard(await call<QueueBoard>('/hospital/queue/status'))}>
        Refresh Queue Board
      </button>
      <hr />
      <div className="form-row">
        <label>Arrivals/hr<input type="number" value={arrivals} onChange={(e) => setArrivals(+e.target.value)} /></label>
        <label>Doctors<input type="number" value={doctors} onChange={(e) => setDoctors(+e.target.value)} /></label>
        <label>Service (min)<input type="number" value={service} onChange={(e) => setService(+e.target.value)} /></label>
      </div>
      <button disabled={busy} onClick={async () => onResult(await call('/hospital/simulate', { method: 'POST', body: { arrivals, doctors, service } }))}>
        Compare FIFO vs Priority Triage
      </button>
      <button disabled={busy} onClick={async () => onResult(await call('/hospital/optimize', { method: 'POST', body: { arrivals, service } }))}>
        Optimize Doctor Staffing
      </button>

      {queueBoard && (
        <div className="sim-box">
          <h3>Live Queue ({queueBoard.waiting_count} waiting · {queueBoard.emergency_waiting} emergency)</h3>
          {queueBoard.entries.slice(0, 8).map((q) => (
            <div key={q.token} className="queue-row">
              <span><b>{q.token}</b> · {q.acuity.toUpperCase()} · {q.stage} · {q.status}</span>
              {q.status === 'waiting' && (
                <button
                  className="mini-btn"
                  onClick={async () => {
                    await call(`/hospital/queue/${q.token}`, { method: 'PATCH', body: { status: 'completed' } });
                    setQueueBoard(await call<QueueBoard>('/hospital/queue/status'));
                  }}
                >
                  Complete
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
