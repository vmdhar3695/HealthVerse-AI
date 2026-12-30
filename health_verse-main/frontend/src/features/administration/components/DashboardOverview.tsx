import {
  Activity,
  BedDouble,
  Building2,
  CalendarDays,
  Clock,
  Download,
  Plus,
  Radio,
  Stethoscope,
  Users,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { API_BASE } from '../../../api/client';
import { firebaseAuth } from '../../../api/firebase';
import type { AdminAnalyticsOverview, AdminCall, AppointmentRecord, HospitalRecord, QueueEntryRecord } from '../types';
import { EmptyState, KpiCard, LoadingSection, StatusBadge } from './AdminUI';

export function DashboardOverview({
  call,
  isSuperAdmin,
  selectedHospitalId,
  hospitals,
  onNavigate,
}: {
  call: AdminCall;
  isSuperAdmin: boolean;
  selectedHospitalId: string;
  hospitals: HospitalRecord[];
  onNavigate: (sectionId: string) => void;
}) {
  const [loading, setLoading] = useState(true);
  const [analytics, setAnalytics] = useState<AdminAnalyticsOverview | null>(null);
  const [recentAppointments, setRecentAppointments] = useState<AppointmentRecord[]>([]);
  const [queueSample, setQueueSample] = useState<QueueEntryRecord[]>([]);

  const scopeParam = selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';

  useEffect(() => {
    let active = true;
    setLoading(true);
    void (async () => {
      const [ov, appts, q] = await Promise.all([
        call<AdminAnalyticsOverview>(`/admin/analytics/overview${scopeParam}`),
        call<AppointmentRecord[]>(`/admin/appointments${scopeParam}`),
        call<{ entries: QueueEntryRecord[] }>(`/admin/queues/live${scopeParam}`),
      ]);
      if (!active) return;
      if (ov) setAnalytics(ov);
      if (appts) setRecentAppointments(appts.slice(0, 6));
      if (q?.entries) setQueueSample(q.entries.filter((e) => ['waiting', 'called', 'in_consultation'].includes(e.status)).slice(0, 5));
      setLoading(false);
    })();
    return () => {
      active = false;
    };
  }, [call, scopeParam]);

  async function downloadCsv(kind: string) {
    const token = await firebaseAuth?.currentUser?.getIdToken();
    const res = await fetch(`${API_BASE}/admin/analytics/export/${kind}${scopeParam}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `healthverse_${kind}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  if (loading && !analytics) {
    return <LoadingSection variant="dashboard" label="Loading real-time clinical operations..." />;
  }

  const k = analytics?.kpis;
  const maxTrend = Math.max(1, ...(analytics?.trend || []).map((t) => t.appointments + t.queue_tokens));
  const maxDept = Math.max(1, ...(analytics?.department_load || []).map((d) => d.volume));
  const activeHospName = selectedHospitalId
    ? hospitals.find((h) => h.id === selectedHospitalId)?.name || 'Selected Hospital'
    : 'All Platform Hospitals';

  return (
    <div className="hv-stack-lg">
      <section className="hv-hero-banner">
        <div>
          <span className="hv-eyebrow">{isSuperAdmin ? 'Platform Command' : 'Hospital Operations'}</span>
          <h2>{isSuperAdmin ? `Clinical Network — ${activeHospName}` : `${activeHospName} Operations Hub`}</h2>
          <p>
            Coordinating hospitals, verified physicians, ML-estimated wait queues, bed capacity, and non-diagnostic
            operational workflows across HealthVerse AI.
          </p>
        </div>
        <div className="hv-hero-actions">
          {(isSuperAdmin || hospitals.length === 0) && (
            <button type="button" className="hv-btn hv-btn-primary" onClick={() => onNavigate('hospitals-add')}>
              <Plus size={16} /> {hospitals.length === 0 ? 'Create Your Hospital' : 'Add Hospital'}
            </button>
          )}
          <button type="button" className="hv-btn hv-btn-teal" onClick={() => onNavigate('queue-live')}>
            <Radio size={16} /> Live Queue
          </button>
          <button type="button" className="hv-btn hv-btn-ghost" onClick={() => void downloadCsv('appointments')}>
            <Download size={15} /> Export CSV
          </button>
        </div>
      </section>

      <div className="hv-kpi-grid">
        {(isSuperAdmin || hospitals.length === 0) && !selectedHospitalId && (
          <KpiCard
            label="Active Hospitals"
            value={k?.hospitals_active ?? '0'}
            hint={`${k?.hospitals_pending ?? 0} pending approvals`}
            icon={Building2}
            tone="indigo"
          />
        )}
        <KpiCard
          label="Verified Doctors"
          value={k?.doctors_active ?? '0'}
          hint={`${k?.staff_active ?? 0} operational staff active`}
          icon={Stethoscope}
          tone="blue"
        />
        <KpiCard
          label="Appointments Managed"
          value={k?.appointments_total ?? '0'}
          hint={`${analytics?.appointment_statuses?.booked ?? 0} upcoming booked`}
          icon={CalendarDays}
          tone="teal"
          spark={(analytics?.trend || []).map((t) => t.appointments)}
        />
        <KpiCard
          label="Live Queue Waiting"
          value={k?.queue_waiting ?? '0'}
          hint={`${k?.emergency_waiting ?? 0} emergency · ~${k?.estimated_avg_wait_min ?? 0}m wait`}
          icon={Clock}
          tone={(k?.emergency_waiting || 0) > 0 ? 'rose' : 'amber'}
          spark={(analytics?.trend || []).map((t) => t.queue_tokens)}
        />
        <KpiCard
          label="Bed Occupancy"
          value={k?.bed_total ? `${k.bed_occupancy_pct}%` : '0%'}
          hint={k?.bed_total ? `${k.bed_occupied} of ${k.bed_total} beds occupied` : 'Configure wards to track beds'}
          icon={BedDouble}
          tone="blue"
        />
        <KpiCard
          label="Registered Patients"
          value={k?.patients_registered ?? '0'}
          hint="Operational profiles (notes RBAC-locked)"
          icon={Users}
          tone="teal"
        />
      </div>

      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>7-Day Patient &amp; Queue Throughput</h3>
              <p>Scheduled appointments paired with live walk-in/checked-in queue demand</p>
            </div>
            <span className="hv-pill-muted">Live Atlas Sync</span>
          </div>
          <div className="hv-bar-timeline">
            {(analytics?.trend || []).map((day) => {
              const total = day.appointments + day.queue_tokens;
              const pct = Math.max(8, Math.round((total / maxTrend) * 100));
              return (
                <div className="hv-timeline-col" key={day.date}>
                  <span className="hv-timeline-count">{total}</span>
                  <div className="hv-timeline-track">
                    <div className="hv-timeline-fill" style={{ height: `${pct}%` }} title={`${day.appointments} appts, ${day.queue_tokens} tokens`} />
                  </div>
                  <small>{day.date.slice(5)}</small>
                </div>
              );
            })}
          </div>
        </article>

        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Department Workload &amp; SimPy Triage</h3>
              <p>Top clinical departments &amp; emergency priority queue impact</p>
            </div>
            <Activity size={18} className="hv-muted-icon" />
          </div>
          {analytics?.department_load?.length ? (
            <div className="hv-dept-bars">
              {analytics.department_load.map((d) => (
                <div key={d.department} className="hv-dept-row">
                  <div className="hv-dept-meta">
                    <span>{d.department}</span>
                    <strong>{d.volume}</strong>
                  </div>
                  <div className="hv-progress-track">
                    <div className="hv-progress-fill" style={{ width: `${Math.round((d.volume / maxDept) * 100)}%` }} />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="hv-muted">No department bookings recorded yet in the selected scope.</p>
          )}
          {analytics?.simpy_preview?.priority_triage && (
            <div className="hv-simpy-strip">
              <div>
                <small>Priority Triage Avg Emergency Wait</small>
                <strong>{analytics.simpy_preview.priority_triage.emergency_avg_wait_min} min</strong>
              </div>
              <div>
                <small>FIFO Emergency Wait</small>
                <strong>{analytics.simpy_preview.fifo?.emergency_avg_wait_min ?? '—'} min</strong>
              </div>
              <div>
                <small>Doctor Utilization (ρ)</small>
                <strong>{analytics.simpy_preview.utilization_rho}</strong>
              </div>
            </div>
          )}
        </article>
      </div>

      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Recent Appointments</h3>
              <p>Latest bookings &amp; operational visit transitions</p>
            </div>
            <button type="button" className="hv-link-btn" onClick={() => onNavigate('appointments-all')}>
              Manage all →
            </button>
          </div>
          {recentAppointments.length ? (
            <div className="hv-table-wrap">
              <table className="hv-table">
                <thead>
                  <tr>
                    <th>Ref</th>
                    <th>Doctor / Dept</th>
                    <th>Scheduled</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {recentAppointments.map((a) => (
                    <tr key={a.id}>
                      <td><code>{a.reference || a.id.slice(0, 8)}</code></td>
                      <td>
                        <strong>{a.doctor_name || 'Assigned Doctor'}</strong>
                        <small className="hv-cell-sub">{a.department}</small>
                      </td>
                      <td>{new Date(a.scheduled_at).toLocaleString()}</td>
                      <td><StatusBadge status={a.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState
              title="No active appointments"
              description="Booked patient slots and admin-scheduled appointments will appear here."
              actionLabel="Open Appointments"
              onAction={() => onNavigate('appointments-all')}
            />
          )}
        </article>

        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Active Queue Tokens</h3>
              <p>Next patients waiting for consultation</p>
            </div>
            <button type="button" className="hv-link-btn" onClick={() => onNavigate('queue-live')}>
              Queue Command →
            </button>
          </div>
          {queueSample.length ? (
            <div className="hv-queue-mini-list">
              {queueSample.map((q) => (
                <div key={q.id} className={`hv-queue-mini hv-acuity-${q.acuity}`}>
                  <div>
                    <strong className="hv-token-tag">{q.token}</strong>
                    <span>{q.patient_name || 'Patient'} · {q.department}</span>
                  </div>
                  <div className="hv-queue-mini-right">
                    <span className="hv-wait-chip">~{q.estimated_wait_min}m</span>
                    <StatusBadge status={q.status} />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              title="Queue is currently clear"
              description="Check in booked appointments or issue walk-in tokens in Queue Command."
              actionLabel="Issue Walk-in Token"
              onAction={() => onNavigate('queue-live')}
            />
          )}
        </article>
      </div>
    </div>
  );
}
