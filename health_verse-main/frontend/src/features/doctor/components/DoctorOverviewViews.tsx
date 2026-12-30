import {
  Activity,
  AlertTriangle,
  CalendarCheck2,
  CalendarClock,
  CalendarDays,
  CheckCircle2,
  ClipboardList,
  Clock,
  FileSearch,
  Megaphone,
  Pill,
  Play,
  Radio,
  Search,
  SkipForward,
  Sparkles,
  Stethoscope,
  Users,
  XCircle,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { EmptyState, KpiCard, LoadingSection, ModalDrawer, StatusBadge } from '../../administration/components/AdminUI';
import type { DoctorAppointment, DoctorCall, DoctorProfile, DoctorQueueEntry } from '../types';

export function DoctorDashboardView({
  call,
  selectedHospitalId,
  onNavigate,
  onStartConsultationFor,
  onOpenPatient,
}: {
  call: DoctorCall;
  selectedHospitalId: string;
  onNavigate: (id: string) => void;
  onStartConsultationFor: (patientId: string, appointmentId?: string) => void;
  onOpenPatient: (patientId: string) => void;
}) {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<{
    profile: DoctorProfile;
    stats: {
      todays_appointments: number;
      waiting_patients: number;
      completed_consultations_today: number;
      total_patients: number;
      follow_ups_required: number;
      pending_reports: number;
      upcoming_appointments: number;
    };
    today_schedule: DoctorAppointment[];
    live_queue_summary: {
      current: DoctorQueueEntry | null;
      next: DoctorQueueEntry | null;
      waiting_count: number;
      emergency_count: number;
      completed_count: number;
      avg_wait_min: number;
    };
    ai_insights: { type: string; title: string; detail: string; disclaimer: string }[];
  } | null>(null);

  const scopeParam = selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';

  useEffect(() => {
    let active = true;
    setLoading(true);
    void (async () => {
      const res = await call<typeof data>(`/doctor/dashboard${scopeParam}`);
      if (!active) return;
      if (res) setData(res);
      setLoading(false);
    })();
    return () => {
      active = false;
    };
  }, [call, scopeParam]);

  if (loading && !data) return <LoadingSection variant="dashboard" label="Loading physician workspace..." />;

  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  const prof = data?.profile;
  const st = data?.stats;
  const q = data?.live_queue_summary;

  return (
    <div className="hv-stack-lg">
      <section className="hv-hero-banner">
        <div>
          <span className="hv-eyebrow">Clinical Workspace · {new Date().toLocaleDateString()}</span>
          <h2>{greeting}, {prof?.full_name || 'Doctor'}!</h2>
          <p>
            {prof?.specialization || 'Clinical Medicine'} · {prof?.department_name || 'OPD'}
            {prof?.hospitals?.[0] ? ` · ${prof.hospitals[0].name}` : ''}. Review today&apos;s appointments, waiting queue,
            authorized patient records, and AI insights.
          </p>
        </div>
        <div className="hv-hero-actions">
          <button type="button" className="hv-btn hv-btn-primary" onClick={() => onNavigate('consultations')}>
            <Stethoscope size={15} /> Start Consultation
          </button>
          <button type="button" className="hv-btn hv-btn-teal" onClick={() => onNavigate('queue-live')}>
            <Radio size={15} /> Live Queue
          </button>
        </div>
      </section>

      <div className="hv-kpi-grid">
        <div role="button" tabIndex={0} onClick={() => onNavigate('appointments-today')} onKeyDown={(e) => e.key === 'Enter' && onNavigate('appointments-today')} style={{ cursor: 'pointer' }}>
          <KpiCard label="Today's Appointments" value={st?.todays_appointments ?? 0} hint={`${st?.upcoming_appointments ?? 0} upcoming`} icon={CalendarDays} tone="blue" />
        </div>
        <div role="button" tabIndex={0} onClick={() => onNavigate('queue-live')} onKeyDown={(e) => e.key === 'Enter' && onNavigate('queue-live')} style={{ cursor: 'pointer' }}>
          <KpiCard label="Waiting Patients" value={st?.waiting_patients ?? 0} hint={`Avg ~${q?.avg_wait_min ?? 0} min wait`} icon={Clock} tone={(q?.emergency_count || 0) > 0 ? 'rose' : 'amber'} />
        </div>
        <div role="button" tabIndex={0} onClick={() => onNavigate('consultations')} onKeyDown={(e) => e.key === 'Enter' && onNavigate('consultations')} style={{ cursor: 'pointer' }}>
          <KpiCard label="Completed Today" value={st?.completed_consultations_today ?? 0} hint="Finalised consultations" icon={CheckCircle2} tone="teal" />
        </div>
        <div role="button" tabIndex={0} onClick={() => onNavigate('patients')} onKeyDown={(e) => e.key === 'Enter' && onNavigate('patients')} style={{ cursor: 'pointer' }}>
          <KpiCard label="Assigned Patients" value={st?.total_patients ?? 0} hint="Consented & booked" icon={Users} tone="indigo" />
        </div>
        <div role="button" tabIndex={0} onClick={() => onNavigate('follow-ups')} onKeyDown={(e) => e.key === 'Enter' && onNavigate('follow-ups')} style={{ cursor: 'pointer' }}>
          <KpiCard label="Follow-ups Required" value={st?.follow_ups_required ?? 0} hint="Scheduled or pending" icon={CalendarClock} tone="amber" />
        </div>
        <div role="button" tabIndex={0} onClick={() => onNavigate('records')} onKeyDown={(e) => e.key === 'Enter' && onNavigate('records')} style={{ cursor: 'pointer' }}>
          <KpiCard label="Pending Reports" value={st?.pending_reports ?? 0} hint="Awaiting clinician review" icon={FileSearch} tone="blue" />
        </div>
      </div>

      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>Quick Clinical Actions</h3>
            <p>Jump directly to patient care, prescriptions, or schedule updates</p>
          </div>
        </div>
        <div className="hv-action-row">
          <button type="button" className="hv-btn hv-btn-primary" onClick={() => onNavigate('consultations')}><Stethoscope size={15} /> Start Consultation</button>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={() => onNavigate('patients')}><Search size={15} /> Search Patient</button>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={() => onNavigate('appointments-today')}><CalendarCheck2 size={15} /> View Appointments</button>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={() => onNavigate('prescriptions')}><Pill size={15} /> Create Prescription</button>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={() => onNavigate('records')}><ClipboardList size={15} /> Review Reports</button>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={() => onNavigate('schedule')}><CalendarClock size={15} /> Manage Schedule</button>
        </div>
      </article>

      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Today&apos;s Appointment Schedule</h3>
              <p>Assigned visits from Patient &amp; Admin portals</p>
            </div>
            <button type="button" className="hv-link-btn" onClick={() => onNavigate('appointments-today')}>All appointments →</button>
          </div>
          {data?.today_schedule?.length ? (
            <div className="hv-queue-list">
              {data.today_schedule.map((a) => (
                <div key={a.id} className="hv-queue-card">
                  <div className="hv-queue-left">
                    <span className="hv-token-badge">{new Date(a.scheduled_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                    <div>
                      <strong>{a.patient_name || 'Patient'}</strong>
                      <small>{a.department} · {a.reason || 'Consultation'}</small>
                    </div>
                  </div>
                  <div className="hv-queue-right">
                    <StatusBadge status={a.status} />
                    {a.patient_id && (
                      <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => onOpenPatient(a.patient_id!)}>
                        View Patient
                      </button>
                    )}
                    {a.patient_id && ['booked', 'confirmed', 'checked_in', 'in_consultation'].includes(a.status) && (
                      <button type="button" className="hv-btn hv-btn-xs hv-btn-teal" onClick={() => onStartConsultationFor(a.patient_id!, a.id)}>
                        Consult
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title="No appointments scheduled today" description="Booked slots for today will appear here automatically." actionLabel="Open Appointments" onAction={() => onNavigate('appointments-today')} />
          )}
        </article>

        <div className="hv-stack-md">
          <article className="hv-card">
            <div className="hv-card-head">
              <div>
                <h3>Live Queue Snapshot</h3>
                <p>Synchronized with Receptionist &amp; Admin check-in</p>
              </div>
              <button type="button" className="hv-link-btn" onClick={() => onNavigate('queue-live')}>Open Live Queue →</button>
            </div>
            <div className="hv-simpy-strip" style={{ marginTop: 0, borderTop: 0, paddingTop: 0 }}>
              <div>
                <small>Currently Consulting</small>
                <strong>{q?.current?.token || 'None'}</strong>
              </div>
              <div>
                <small>Next Waiting Token</small>
                <strong>{q?.next?.token || 'Queue clear'}</strong>
              </div>
              <div>
                <small>Completed / Avg Wait</small>
                <strong>{q?.completed_count ?? 0} · ~{q?.avg_wait_min ?? 0}m</strong>
              </div>
            </div>
          </article>

          <article className="hv-card">
            <div className="hv-card-head">
              <div>
                <h3><Sparkles size={16} className="hv-inline-icon" /> AI Decision-Support Insights</h3>
                <p>Suggestions generated from authorized records (clinician review required)</p>
              </div>
              <button type="button" className="hv-link-btn" onClick={() => onNavigate('ai-assistant')}>Open AI Assistant →</button>
            </div>
            {data?.ai_insights?.length ? (
              <div className="hv-queue-list">
                {data.ai_insights.map((ins, i) => (
                  <div key={i} className="hv-privacy-banner" style={{ marginBottom: 0, alignItems: 'flex-start', flexDirection: 'column' }}>
                    <strong>{ins.title}</strong>
                    <span>{ins.detail}</span>
                    <small className="hv-muted">{ins.disclaimer}</small>
                  </div>
                ))}
              </div>
            ) : (
              <p className="hv-muted">No pending alerts right now. Open AI Health Assistant to summarize or compare authorized reports.</p>
            )}
          </article>
        </div>
      </div>
    </div>
  );
}

export function DoctorAppointmentsView({
  initialFilter = 'all',
  call,
  selectedHospitalId,
  onStartConsultationFor,
  onOpenPatient,
}: {
  initialFilter?: string;
  call: DoctorCall;
  selectedHospitalId: string;
  onStartConsultationFor: (patientId: string, appointmentId?: string) => void;
  onOpenPatient: (patientId: string) => void;
}) {
  const [loading, setLoading] = useState(true);
  const [category, setCategory] = useState(initialFilter);
  const [search, setSearch] = useState('');
  const [appointments, setAppointments] = useState<DoctorAppointment[]>([]);
  const [calendarView, setCalendarView] = useState<'list' | 'day' | 'week' | 'month'>(initialFilter === 'calendar' ? 'week' : 'list');
  const [cancelModal, setCancelModal] = useState<DoctorAppointment | null>(null);
  const [reschedModal, setReschedModal] = useState<DoctorAppointment | null>(null);
  const [reason, setReason] = useState('');
  const [requestedTime, setRequestedTime] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    if (initialFilter === 'calendar') {
      setCalendarView('week');
      setCategory('all');
    } else {
      setCalendarView('list');
      setCategory(initialFilter);
    }
  }, [initialFilter]);

  async function refresh() {
    setLoading(true);
    const params = new URLSearchParams();
    if (category && category !== 'all') params.set('category', category);
    if (selectedHospitalId) params.set('hospital_id', selectedHospitalId);
    if (search.trim()) params.set('search', search.trim());
    const rows = await call<DoctorAppointment[]>(`/doctor/appointments?${params.toString()}`);
    if (rows) setAppointments(rows);
    setLoading(false);
  }

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [category, selectedHospitalId]);

  async function act(id: string, action: 'confirm' | 'complete') {
    const res = await call(`/doctor/appointments/${encodeURIComponent(id)}/${action}`, { method: 'PATCH' });
    if (res) {
      setNotice(`Appointment marked ${action}.`);
      await refresh();
    }
  }

  async function submitCancel(ev: React.FormEvent) {
    ev.preventDefault();
    if (!cancelModal) return;
    const res = await call(`/doctor/appointments/${encodeURIComponent(cancelModal.id)}/cancel`, { method: 'PATCH', body: { reason } });
    if (res) {
      setCancelModal(null);
      setReason('');
      setNotice('Appointment cancelled & patient notified.');
      await refresh();
    }
  }

  async function submitResched(ev: React.FormEvent) {
    ev.preventDefault();
    if (!reschedModal) return;
    const res = await call(`/doctor/appointments/${encodeURIComponent(reschedModal.id)}/reschedule-request`, {
      method: 'PATCH',
      body: { reason, requested_time: requestedTime },
    });
    if (res) {
      setReschedModal(null);
      setReason('');
      setRequestedTime('');
      setNotice('Rescheduling request sent.');
      await refresh();
    }
  }

  const groupedByDay = appointments.reduce<Record<string, DoctorAppointment[]>>((acc, a) => {
    const day = String(a.scheduled_at).slice(0, 10);
    acc[day] = acc[day] || [];
    acc[day].push(a);
    return acc;
  }, {});

  return (
    <div className="hv-stack-md">
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>My Appointments</h3>
            <p>Synchronized in real time with Patient Portal bookings &amp; Admin Check-in</p>
          </div>
          <div className="hv-toolbar">
            <div className="hv-input-icon">
              <Search size={15} />
              <input value={search} onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && void refresh()} placeholder="Search ref or patient..." />
            </div>
            <button type="button" className="hv-btn hv-btn-secondary" onClick={() => void refresh()}>Filter</button>
          </div>
        </div>

        <div className="hv-action-row" style={{ marginBottom: 14 }}>
          {[
            { id: 'all', label: 'All' },
            { id: 'today', label: 'Today' },
            { id: 'upcoming', label: 'Upcoming' },
            { id: 'pending', label: 'Pending / Booked' },
            { id: 'completed', label: 'Completed' },
            { id: 'cancelled', label: 'Cancelled' },
          ].map((c) => (
            <button
              key={c.id}
              type="button"
              className={`hv-btn hv-btn-xs ${calendarView === 'list' && category === c.id ? 'hv-btn-primary' : 'hv-btn-secondary'}`}
              onClick={() => { setCalendarView('list'); setCategory(c.id); }}
            >
              {c.label}
            </button>
          ))}
          {(['day', 'week', 'month'] as const).map((cv) => (
            <button
              key={cv}
              type="button"
              className={`hv-btn hv-btn-xs ${calendarView === cv ? 'hv-btn-teal' : 'hv-btn-secondary'}`}
              onClick={() => setCalendarView(cv)}
            >
              {cv.toUpperCase()} Calendar
            </button>
          ))}
        </div>

        {notice && <div className="hv-banner-ok">{notice}</div>}

        {loading ? (
          <LoadingSection label="Loading appointments..." />
        ) : calendarView !== 'list' ? (
          <div className="hv-role-grid">
            {Object.entries(groupedByDay).sort(([a], [b]) => a.localeCompare(b)).slice(0, calendarView === 'day' ? 1 : calendarView === 'week' ? 7 : 31).map(([day, list]) => (
              <section key={day} className="hv-role-card">
                <div className="hv-role-card-head">
                  <strong>{day}</strong>
                  <span className="hv-chip">{list.length} visit(s)</span>
                </div>
                {list.map((a) => (
                  <div key={a.id} style={{ padding: '8px 0', borderTop: '1px solid #e2e8f0' }}>
                    <div className="hv-role-card-head">
                      <span>{new Date(a.scheduled_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} · {a.patient_name || 'Patient'}</span>
                      <StatusBadge status={a.status} />
                    </div>
                    <small className="hv-cell-sub">{a.department} · {a.appointment_type || 'in-person'}</small>
                  </div>
                ))}
              </section>
            ))}
          </div>
        ) : appointments.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead>
                <tr>
                  <th>Reference</th>
                  <th>Patient &amp; Reason</th>
                  <th>Department &amp; Type</th>
                  <th>Scheduled</th>
                  <th>Status</th>
                  <th>Clinical Actions</th>
                </tr>
              </thead>
              <tbody>
                {appointments.map((a) => (
                  <tr key={a.id}>
                    <td><code>{a.reference || a.id.slice(0, 8)}</code></td>
                    <td>
                      <strong>{a.patient_name || 'Patient'}</strong>
                      <small className="hv-cell-sub">{a.reason || 'Consultation'}</small>
                    </td>
                    <td>
                      {a.department}
                      <small className="hv-cell-sub">{a.appointment_type || 'in-person'}</small>
                    </td>
                    <td>{new Date(a.scheduled_at).toLocaleString()}</td>
                    <td><StatusBadge status={a.status} /></td>
                    <td>
                      <div className="hv-action-row">
                        {a.patient_id && (
                          <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => onOpenPatient(a.patient_id!)}>
                            Patient
                          </button>
                        )}
                        {a.status === 'booked' && (
                          <button type="button" className="hv-btn hv-btn-xs hv-btn-primary" onClick={() => void act(a.id, 'confirm')}>
                            Confirm
                          </button>
                        )}
                        {a.patient_id && ['booked', 'confirmed', 'checked_in', 'in_consultation'].includes(a.status) && (
                          <button type="button" className="hv-btn hv-btn-xs hv-btn-teal" onClick={() => onStartConsultationFor(a.patient_id!, a.id)}>
                            Start Consult
                          </button>
                        )}
                        {['booked', 'confirmed', 'checked_in'].includes(a.status) && (
                          <>
                            <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => { setReschedModal(a); setReason(''); }}>
                              Reschedule
                            </button>
                            <button type="button" className="hv-btn hv-btn-xs hv-btn-rose" onClick={() => { setCancelModal(a); setReason(''); }}>
                              <XCircle size={12} /> Cancel
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="No appointments found" description="Bookings created in Patient Portal or Admin Portal for you will appear here." />
        )}
      </article>

      <ModalDrawer open={Boolean(cancelModal)} title={`Cancel Appointment ${cancelModal?.reference || ''}`} onClose={() => setCancelModal(null)}>
        <form onSubmit={submitCancel} className="hv-form-grid">
          <label className="hv-col-span-2">
            Cancellation Reason *
            <textarea rows={3} required value={reason} onChange={(e) => setReason(e.target.value)} placeholder="State reason to notify patient & hospital desk..." />
          </label>
          <div className="hv-col-span-2 hv-wizard-footer">
            <button type="submit" className="hv-btn hv-btn-rose">Confirm Cancellation</button>
          </div>
        </form>
      </ModalDrawer>

      <ModalDrawer open={Boolean(reschedModal)} title={`Request Reschedule ${reschedModal?.reference || ''}`} onClose={() => setReschedModal(null)}>
        <form onSubmit={submitResched} className="hv-form-grid">
          <label className="hv-col-span-2">
            Preferred New Time
            <input type="datetime-local" value={requestedTime} onChange={(e) => setRequestedTime(e.target.value)} />
          </label>
          <label className="hv-col-span-2">
            Reason for Rescheduling *
            <textarea rows={2} required value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
          <div className="hv-col-span-2 hv-wizard-footer">
            <button type="submit" className="hv-btn hv-btn-primary">Send Reschedule Request</button>
          </div>
        </form>
      </ModalDrawer>
    </div>
  );
}

export function DoctorLiveQueueView({
  call,
  selectedHospitalId,
  onStartConsultationFor,
}: {
  call: DoctorCall;
  selectedHospitalId: string;
  onStartConsultationFor: (patientId: string, appointmentId?: string) => void;
}) {
  const [loading, setLoading] = useState(true);
  const [historyMode, setHistoryMode] = useState(false);
  const [queue, setQueue] = useState<{
    current: DoctorQueueEntry | null;
    next: DoctorQueueEntry | null;
    waiting_count: number;
    emergency_count: number;
    completed_count: number;
    avg_wait_min: number;
    entries: DoctorQueueEntry[];
  } | null>(null);
  const [notice, setNotice] = useState('');

  async function refresh() {
    const scope = selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';
    const res = await call<typeof queue>(`/doctor/queue/${historyMode ? 'history' : 'today'}${scope}`);
    if (res) setQueue(res);
    setLoading(false);
  }

  useEffect(() => {
    setLoading(true);
    void refresh();
    const timer = window.setInterval(() => {
      void refresh();
    }, 10000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [historyMode, selectedHospitalId]);

  async function act(id: string, action: 'call' | 'start' | 'complete' | 'skip' | 'no-show') {
    const res = await call<DoctorQueueEntry>(`/doctor/queue/${encodeURIComponent(id)}/${action}`, {
      method: 'PATCH',
      body: { reason: action === 'skip' ? 'Doctor skipped temporarily' : '' },
    });
    if (res) {
      setNotice(`Token ${res.token} -> ${res.status}`);
      await refresh();
    }
  }

  if (loading && !queue) return <LoadingSection label="Syncing live hospital queue..." />;

  const waiting = (queue?.entries || []).filter((e) => e.status === 'waiting');
  const active = (queue?.entries || []).filter((e) => ['called', 'in_consultation'].includes(e.status));
  const done = (queue?.entries || []).filter((e) => ['completed', 'skipped', 'no_show'].includes(e.status));

  return (
    <div className="hv-stack-md">
      <div className="hv-kpi-grid">
        <KpiCard label="Current Token" value={queue?.current?.token || '—'} hint={queue?.current?.patient_name || 'No active consult'} icon={Stethoscope} tone="teal" />
        <KpiCard label="Next Waiting" value={queue?.next?.token || '—'} hint={queue?.next?.patient_name || 'Queue clear'} icon={Megaphone} tone="blue" />
        <KpiCard label="Waiting Patients" value={queue?.waiting_count ?? 0} hint={`~${queue?.avg_wait_min ?? 0} min avg wait`} icon={Activity} tone="amber" />
        <KpiCard label="Emergency Priority" value={queue?.emergency_count ?? 0} icon={AlertTriangle} tone="rose" />
      </div>

      {notice && <div className="hv-banner-ok">{notice}</div>}

      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Waiting Queue ({waiting.length})</h3>
              <p>Live updates from Admin/Receptionist check-in desk (auto-refreshes every 10s)</p>
            </div>
            <div className="hv-toolbar">
              <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => setHistoryMode(!historyMode)}>
                {historyMode ? 'Active Today' : 'Queue History'}
              </button>
              {queue?.next && (
                <button type="button" className="hv-btn hv-btn-teal" onClick={() => void act(queue.next!.id, 'call')}>
                  <Megaphone size={15} /> Call Next ({queue.next.token})
                </button>
              )}
            </div>
          </div>
          {waiting.length ? (
            <div className="hv-queue-list">
              {waiting.map((q) => (
                <div key={q.id} className={`hv-queue-card hv-acuity-${q.acuity}`}>
                  <div className="hv-queue-left">
                    <span className="hv-token-badge">{q.token}</span>
                    <div>
                      <strong>{q.patient_name || 'Patient'}</strong>
                      <small>{q.department} · ~{q.estimated_wait_min}m wait</small>
                    </div>
                  </div>
                  <div className="hv-queue-right">
                    <StatusBadge status={q.acuity} />
                    <button type="button" className="hv-btn hv-btn-xs hv-btn-primary" onClick={() => void act(q.id, 'call')}>Call</button>
                    <button type="button" className="hv-btn hv-btn-xs hv-btn-teal" onClick={() => void act(q.id, 'start')}><Play size={12} /> Start</button>
                    <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => void act(q.id, 'skip')}><SkipForward size={12} /> Skip</button>
                    <button type="button" className="hv-btn hv-btn-xs hv-btn-rose" onClick={() => void act(q.id, 'no-show')}>No Show</button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title="No waiting patients" description="Checked-in patients and walk-in tokens appear here in priority order." />
          )}
        </article>

        <div className="hv-stack-md">
          <article className="hv-card">
            <div className="hv-card-head">
              <div>
                <h3>Called / In Consultation ({active.length})</h3>
                <p>Complete consultation or open the Clinical Consultation Workspace</p>
              </div>
            </div>
            {active.length ? (
              <div className="hv-queue-list">
                {active.map((q) => (
                  <div key={q.id} className="hv-queue-card">
                    <div className="hv-queue-left">
                      <span className="hv-token-badge">{q.token}</span>
                      <div>
                        <strong>{q.patient_name || 'Patient'}</strong>
                        <small>{q.department}</small>
                      </div>
                    </div>
                    <div className="hv-queue-right">
                      <StatusBadge status={q.status} />
                      {q.status === 'called' && (
                        <button type="button" className="hv-btn hv-btn-xs hv-btn-primary" onClick={() => void act(q.id, 'start')}>Start</button>
                      )}
                      {q.appointment_id && (
                        <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => onStartConsultationFor('', q.appointment_id)}>Open Notes</button>
                      )}
                      <button type="button" className="hv-btn hv-btn-xs hv-btn-teal" onClick={() => void act(q.id, 'complete')}>Complete</button>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="hv-muted">Call the next waiting token to bring a patient into consultation.</p>
            )}
          </article>

          <article className="hv-card">
            <div className="hv-card-head">
              <div><h3>Completed &amp; History ({done.length})</h3></div>
            </div>
            {done.slice(0, 8).map((d) => (
              <div key={d.id} className="hv-queue-mini" style={{ marginBottom: 6 }}>
                <div><strong className="hv-token-tag">{d.token}</strong> <span>{d.patient_name}</span></div>
                <StatusBadge status={d.status} />
              </div>
            ))}
          </article>
        </div>
      </div>
    </div>
  );
}
