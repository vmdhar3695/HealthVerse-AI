import {
  Activity,
  Bot,
  CalendarDays,
  CheckCircle2,
  ClipboardList,
  Download,
  FileSearch,
  FileText,
  GitCompare,
  Lock,
  Pill,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Stethoscope,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { API_BASE } from '../../../api/client';
import { firebaseAuth } from '../../../api/firebase';
import { EmptyState, LoadingSection, StatusBadge } from '../../administration/components/AdminUI';
import type {
  DoctorAppointment,
  DoctorCall,
  DoctorConsultation,
  DoctorFollowUp,
  DoctorPatientSummary,
  DoctorPrescription,
  DoctorReport,
} from '../types';

export function DoctorPatientsView({
  initialPatientId = '',
  call,
  selectedHospitalId,
  onStartConsultationFor,
}: {
  initialPatientId?: string;
  call: DoctorCall;
  selectedHospitalId: string;
  onStartConsultationFor: (patientId: string, appointmentId?: string) => void;
}) {
  const [loading, setLoading] = useState(true);
  const [category, setCategory] = useState('all');
  const [search, setSearch] = useState('');
  const [patients, setPatients] = useState<DoctorPatientSummary[]>([]);
  const [selectedPid, setSelectedPid] = useState(initialPatientId);
  const [profileTab, setProfileTab] = useState<
    'overview' | 'history' | 'reports' | 'ai' | 'trends' | 'consultations' | 'prescriptions' | 'appointments' | 'follow-ups'
  >('overview');
  const [profileLoading, setProfileLoading] = useState(false);
  const [detail, setDetail] = useState<{
    patient: DoctorPatientSummary;
    has_consent: boolean;
    passport: Record<string, Array<Record<string, unknown>>> | null;
    reports: DoctorReport[];
    consultations: DoctorConsultation[];
    prescriptions: DoctorPrescription[];
    appointments: DoctorAppointment[];
    follow_ups: DoctorFollowUp[];
  } | null>(null);
  const [aiSummary, setAiSummary] = useState<{
    summary: string;
    conditions: string[];
    medications: string[];
    missingInformation: string[];
    sources: string[];
    disclaimer: string;
  } | null>(null);
  const [trends, setTrends] = useState<Record<string, { date: string; value: number; unit: string; label: string }[]> | null>(null);

  useEffect(() => {
    if (initialPatientId) setSelectedPid(initialPatientId);
  }, [initialPatientId]);

  async function refreshList() {
    setLoading(true);
    const params = new URLSearchParams({ category });
    if (selectedHospitalId) params.set('hospital_id', selectedHospitalId);
    if (search.trim()) params.set('search', search.trim());
    const rows = await call<DoctorPatientSummary[]>(`/doctor/patients?${params.toString()}`);
    if (rows) setPatients(rows);
    setLoading(false);
  }

  useEffect(() => {
    void refreshList();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [category, selectedHospitalId]);

  useEffect(() => {
    if (!selectedPid) {
      setDetail(null);
      return;
    }
    setProfileLoading(true);
    setAiSummary(null);
    setTrends(null);
    void (async () => {
      const res = await call<typeof detail>(`/doctor/patients/${encodeURIComponent(selectedPid)}`);
      if (res) setDetail(res);
      setProfileLoading(false);
    })();
  }, [call, selectedPid]);

  async function loadSummary() {
    if (!selectedPid) return;
    const res = await call<typeof aiSummary>('/doctor/ai/patient-summary', { method: 'POST', body: { patientId: selectedPid } });
    if (res) setAiSummary(res);
  }

  async function loadTrends() {
    if (!selectedPid) return;
    const res = await call<{ trends: typeof trends }>(`/doctor/ai/health-trends/${encodeURIComponent(selectedPid)}`);
    if (res?.trends) setTrends(res.trends);
  }

  return (
    <div className="hv-stack-md">
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>My Accessible Patients</h3>
            <p>Patients assigned via appointments or explicit Patient Portal consent grants.</p>
          </div>
          <div className="hv-toolbar">
            <div className="hv-input-icon">
              <Search size={15} />
              <input value={search} onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && void refreshList()} placeholder="Search name, ID or code..." />
            </div>
            <button type="button" className="hv-btn hv-btn-secondary" onClick={() => void refreshList()}>Search</button>
          </div>
        </div>

        <div className="hv-action-row" style={{ marginBottom: 14 }}>
          {[
            { id: 'all', label: 'All Patients' },
            { id: 'new', label: 'New Patients' },
            { id: 'active', label: 'Active Upcoming' },
            { id: 'follow_up', label: 'Follow-up Required' },
            { id: 'recent', label: 'Recently Consulted' },
          ].map((c) => (
            <button
              key={c.id}
              type="button"
              className={`hv-btn hv-btn-xs ${category === c.id ? 'hv-btn-primary' : 'hv-btn-secondary'}`}
              onClick={() => setCategory(c.id)}
            >
              {c.label}
            </button>
          ))}
        </div>

        {loading ? (
          <LoadingSection label="Loading assigned patient directory..." />
        ) : patients.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead>
                <tr>
                  <th>Patient</th>
                  <th>Age / Gender</th>
                  <th>Contact</th>
                  <th>Last Visit</th>
                  <th>Records &amp; Consent</th>
                  <th>Alerts</th>
                  <th>Profile</th>
                </tr>
              </thead>
              <tbody>
                {patients.map((p) => (
                  <tr key={p.patient_id}>
                    <td>
                      <strong>{p.full_name}</strong>
                      <small className="hv-cell-sub"><code>{p.patient_code}</code></small>
                    </td>
                    <td>{p.age ?? '—'} yrs · {p.gender}</td>
                    <td>{p.contact || '—'}</td>
                    <td>{p.last_visit ? new Date(p.last_visit).toLocaleDateString() : 'First visit'}</td>
                    <td>
                      {p.has_consent ? (
                        <span className="hv-badge hv-badge-emerald"><ShieldCheck size={12} /> Consented · {p.report_count} PDF</span>
                      ) : (
                        <span className="hv-badge hv-badge-amber"><Lock size={12} /> Consent Needed</span>
                      )}
                    </td>
                    <td>
                      <div className="hv-chip-row">
                        {p.alerts.length ? p.alerts.map((a) => <span key={a} className="hv-chip">{a}</span>) : <span className="hv-muted">—</span>}
                      </div>
                    </td>
                    <td>
                      <button type="button" className="hv-btn hv-btn-xs hv-btn-primary" onClick={() => { setSelectedPid(p.patient_id); setProfileTab('overview'); }}>
                        View Profile
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="No patients match filter" description="Patients booking appointments or granting Passport consent appear here automatically." />
        )}
      </article>

      {selectedPid && (
        <article className="hv-card">
          {profileLoading || !detail ? (
            <LoadingSection label="Opening authorized patient workspace..." />
          ) : (
            <div className="hv-stack-md">
              <div className="hv-card-head">
                <div>
                  <h3>{detail.patient.full_name} · <code>{detail.patient.patient_code}</code></h3>
                  <p>
                    {detail.patient.age ?? '—'} yrs · {detail.patient.gender} · Contact {detail.patient.contact} ·{' '}
                    {detail.has_consent ? 'Active Patient Consent Granted' : 'Awaiting Patient Consent for Passport Records'}
                  </p>
                </div>
                <div className="hv-action-row">
                  <button type="button" className="hv-btn hv-btn-teal" onClick={() => onStartConsultationFor(detail.patient.patient_id)}>
                    <Stethoscope size={15} /> Start Consultation
                  </button>
                  <button type="button" className="hv-btn hv-btn-secondary" onClick={() => setSelectedPid('')}>Close</button>
                </div>
              </div>

              <div className="hv-action-row">
                {(
                  [
                    ['overview', 'Overview'],
                    ['history', 'Medical History'],
                    ['reports', 'Medical Reports'],
                    ['ai', 'AI Summary'],
                    ['trends', 'Health Trends'],
                    ['consultations', 'Consultations'],
                    ['prescriptions', 'Prescriptions'],
                    ['appointments', 'Appointments'],
                    ['follow-ups', 'Follow-ups'],
                  ] as const
                ).map(([tid, label]) => (
                  <button
                    key={tid}
                    type="button"
                    className={`hv-btn hv-btn-xs ${profileTab === tid ? 'hv-btn-primary' : 'hv-btn-secondary'}`}
                    onClick={() => {
                      setProfileTab(tid);
                      if (tid === 'ai' && !aiSummary && detail.has_consent) void loadSummary();
                      if (tid === 'trends' && !trends && detail.has_consent) void loadTrends();
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {!detail.has_consent && ['history', 'reports', 'ai', 'trends'].includes(profileTab) ? (
                <div className="hv-privacy-banner">
                  <Lock size={16} />
                  <span>Explicit patient consent in the Patient Portal is required before reading private Passport records, uploaded reports, or HealthTwin metrics.</span>
                </div>
              ) : profileTab === 'overview' ? (
                <div className="hv-two-col">
                  <div className="hv-role-card">
                    <strong>Clinical Profile Summary</strong>
                    <small className="hv-cell-sub">Total Visits: {detail.patient.visit_count}</small>
                    <small className="hv-cell-sub">Uploaded Reports: {detail.reports.length}</small>
                    <small className="hv-cell-sub">Finalised Consultations: {detail.consultations.filter((c) => c.status !== 'DRAFT').length}</small>
                    <small className="hv-cell-sub">Prescriptions Issued: {detail.prescriptions.length}</small>
                  </div>
                  <div className="hv-role-card">
                    <strong>Recent Consent &amp; Alerts</strong>
                    <div className="hv-chip-row">
                      {detail.patient.alerts.length ? detail.patient.alerts.map((a) => <span key={a} className="hv-chip">{a}</span>) : <span className="hv-muted">No clinical alerts flagged.</span>}
                    </div>
                  </div>
                </div>
              ) : profileTab === 'history' && detail.passport ? (
                <div className="hv-two-col">
                  <div className="hv-role-card">
                    <strong>Documented Conditions ({(detail.passport.conditions || []).length})</strong>
                    {(detail.passport.conditions || []).slice(0, 8).map((c, idx) => (
                      <small key={idx} className="hv-cell-sub">• {String(c.DESCRIPTION || 'Condition')} ({String(c.START || '').slice(0, 10)})</small>
                    ))}
                  </div>
                  <div className="hv-role-card">
                    <strong>Medications ({(detail.passport.medications || []).length})</strong>
                    {(detail.passport.medications || []).slice(0, 8).map((m, idx) => (
                      <small key={idx} className="hv-cell-sub">• {String(m.DESCRIPTION || 'Medication')} ({String(m.START || '').slice(0, 10)})</small>
                    ))}
                  </div>
                </div>
              ) : profileTab === 'reports' ? (
                detail.reports.length ? (
                  <div className="hv-table-wrap">
                    <table className="hv-table">
                      <thead><tr><th>Report</th><th>Uploaded</th><th>Extracted Labs</th><th>Status</th></tr></thead>
                      <tbody>
                        {detail.reports.map((r) => (
                          <tr key={r.id}>
                            <td><strong>{r.name}</strong></td>
                            <td>{new Date(r.uploaded_at).toLocaleDateString()}</td>
                            <td>{r.extracted_labs?.length ?? 0} metrics</td>
                            <td><StatusBadge status={r.review_status || (r.labs_verified ? 'reviewed' : 'pending_review')} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <EmptyState title="No uploaded PDFs" description="Patient has not uploaded PDF medical reports yet." />
                )
              ) : profileTab === 'ai' ? (
                aiSummary ? (
                  <div className="hv-role-card">
                    <strong><Sparkles size={15} className="hv-inline-icon" /> AI Clinical Summary</strong>
                    <p style={{ margin: '6px 0' }}>{aiSummary.summary}</p>
                    <small className="hv-cell-sub"><b>Conditions:</b> {aiSummary.conditions.join(', ') || 'None recorded'}</small>
                    <small className="hv-cell-sub"><b>Medications:</b> {aiSummary.medications.join(', ') || 'None recorded'}</small>
                    {aiSummary.missingInformation.length > 0 && (
                      <small className="hv-cell-sub"><b>Missing info:</b> {aiSummary.missingInformation.join(' ')}</small>
                    )}
                    <small className="hv-muted">{aiSummary.disclaimer}</small>
                  </div>
                ) : (
                  <button type="button" className="hv-btn hv-btn-primary" onClick={() => void loadSummary()}>Generate AI Patient Summary</button>
                )
              ) : profileTab === 'trends' ? (
                trends ? (
                  <div className="hv-two-col">
                    {Object.entries(trends).map(([key, pts]) => (
                      <div key={key} className="hv-role-card">
                        <strong style={{ textTransform: 'capitalize' }}>{key.replace('_', ' ')} ({pts.length} pts)</strong>
                        {pts.length ? (
                          pts.map((pt, i) => (
                            <small key={i} className="hv-cell-sub">{pt.date}: <b>{pt.value} {pt.unit}</b> ({pt.label})</small>
                          ))
                        ) : (
                          <small className="hv-muted">Insufficient longitudinal points recorded.</small>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <button type="button" className="hv-btn hv-btn-primary" onClick={() => void loadTrends()}>Load Health Trends</button>
                )
              ) : profileTab === 'consultations' ? (
                detail.consultations.length ? detail.consultations.map((c) => (
                  <div key={c.id} className="hv-role-card">
                    <div className="hv-role-card-head"><strong>{c.chief_complaint || 'Consultation'}</strong><StatusBadge status={c.status} /></div>
                    <small className="hv-cell-sub">Diagnosis: {c.diagnosis.join(', ') || '—'} · Plan: {c.treatment_plan || '—'}</small>
                  </div>
                )) : <EmptyState title="No consultations recorded" description="Start a consultation to record clinical notes and diagnosis." />
              ) : profileTab === 'prescriptions' ? (
                detail.prescriptions.length ? detail.prescriptions.map((rx) => (
                  <div key={rx.id} className="hv-role-card">
                    <div className="hv-role-card-head"><strong>{rx.id}</strong><StatusBadge status={rx.status} /></div>
                    {rx.medicines.map((m, idx) => (
                      <small key={idx} className="hv-cell-sub">• {m.name} {m.dosage} — {m.frequency} ({m.duration})</small>
                    ))}
                  </div>
                )) : <EmptyState title="No prescriptions issued" description="Create a prescription from the Prescriptions workspace." />
              ) : profileTab === 'appointments' ? (
                detail.appointments.map((a) => (
                  <div key={a.id} className="hv-queue-mini">
                    <div><code>{a.reference}</code> <span>{a.department} · {new Date(a.scheduled_at).toLocaleString()}</span></div>
                    <StatusBadge status={a.status} />
                  </div>
                ))
              ) : (
                detail.follow_ups.map((f) => (
                  <div key={f.id} className="hv-queue-mini">
                    <div><strong>{f.follow_up_date}</strong> <span>{f.reason}</span></div>
                    <StatusBadge status={f.status} />
                  </div>
                ))
              )}
            </div>
          )}
        </article>
      )}
    </div>
  );
}

export function DoctorReportsAndAiView({
  mode,
  call,
  selectedHospitalId,
}: {
  mode: 'records' | 'ai-assistant';
  call: DoctorCall;
  selectedHospitalId: string;
}) {
  const [loading, setLoading] = useState(true);
  const [patients, setPatients] = useState<DoctorPatientSummary[]>([]);
  const [selectedPid, setSelectedPid] = useState('');
  const [reports, setReports] = useState<DoctorReport[]>([]);
  const [selectedReport, setSelectedReport] = useState<DoctorReport | null>(null);
  const [pdfUrl, setPdfUrl] = useState('');
  const [reviewStatus, setReviewStatus] = useState('reviewed');
  const [reviewComment, setReviewComment] = useState('');
  const [notice, setNotice] = useState('');
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadCategory, setUploadCategory] = useState('Doctor-Uploaded Documents');

  // AI Assistant state
  const [selectedReportIds, setSelectedReportIds] = useState<string[]>([]);
  const [question, setQuestion] = useState('Compare the patient’s latest report values with previous measurements.');
  const [aiResult, setAiResult] = useState<Record<string, unknown> | null>(null);
  const [aiBusy, setAiBusy] = useState(false);

  useEffect(() => {
    setLoading(true);
    const scope = selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';
    void (async () => {
      const pts = await call<DoctorPatientSummary[]>(`/doctor/patients${scope}`);
      if (pts) {
        const consented = pts.filter((p) => p.has_consent);
        setPatients(consented);
        if (consented[0]) setSelectedPid(consented[0].patient_id);
      }
      setLoading(false);
    })();
  }, [call, selectedHospitalId]);

  useEffect(() => {
    if (!selectedPid) {
      setReports([]);
      setSelectedReport(null);
      return;
    }
    void (async () => {
      const list = await call<DoctorReport[]>(`/doctor/patients/${encodeURIComponent(selectedPid)}/reports`);
      if (list) {
        setReports(list);
        setSelectedReport(list[0] || null);
        setSelectedReportIds(list.slice(0, 2).map((r) => r.id));
      }
    })();
  }, [call, selectedPid]);

  useEffect(() => {
    let active = true;
    let objectUrl = '';
    if (!selectedReport || mode !== 'records') {
      setPdfUrl('');
      return;
    }
    void (async () => {
      const token = await firebaseAuth?.currentUser?.getIdToken();
      const resp = await fetch(`${API_BASE}/doctor/reports/${encodeURIComponent(selectedReport.id)}/file`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!resp.ok || !active) return;
      objectUrl = URL.createObjectURL(await resp.blob());
      if (active) setPdfUrl(objectUrl);
    })();
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [mode, selectedReport]);

  async function saveReview(ev: React.FormEvent) {
    ev.preventDefault();
    if (!selectedReport) return;
    const res = await call<DoctorReport>(`/doctor/reports/${encodeURIComponent(selectedReport.id)}/review`, {
      method: 'PATCH',
      body: { review_status: reviewStatus, comment: reviewComment },
    });
    if (res) {
      setNotice(`Report marked as ${reviewStatus}.`);
      setReviewComment('');
      setSelectedReport(res);
      setReports((prev) => prev.map((r) => (r.id === res.id ? res : r)));
    }
  }

  async function runAiAction(kind: 'summary' | 'ask' | 'compare' | 'risks') {
    if (!selectedPid) return;
    setAiBusy(true);
    let res: Record<string, unknown> | null = null;
    if (kind === 'summary') {
      res = await call('/doctor/ai/patient-summary', { method: 'POST', body: { patientId: selectedPid } });
    } else if (kind === 'ask') {
      res = await call('/doctor/ai/ask', { method: 'POST', body: { patientId: selectedPid, question, reportIds: selectedReportIds } });
    } else if (kind === 'compare') {
      res = await call('/doctor/ai/compare-reports', { method: 'POST', body: { patientId: selectedPid, reportIds: selectedReportIds } });
    } else {
      res = await call('/doctor/ai/risk-insights', { method: 'POST', body: { patientId: selectedPid } });
    }
    if (res) setAiResult(res);
    setAiBusy(false);
  }

  if (loading) return <LoadingSection label="Loading consented patient reports & AI workspace..." />;

  if (!patients.length) {
    return (
      <article className="hv-card">
        <EmptyState
          title="No consented patient records available"
          description="Ask patients to grant Passport access in their Patient Portal Privacy & Consent panel to review uploaded reports or run AI analysis."
        />
      </article>
    );
  }

  return (
    <div className="hv-stack-md">
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>{mode === 'records' ? 'Medical Reports & Document Viewer' : 'AI Health Assistant (Grounded Decision Support)'}</h3>
            <p>
              {mode === 'records'
                ? 'Inspect original PDF uploads alongside AI-extracted laboratory metrics.'
                : 'Summaries, comparisons, and risk suggestions strictly cite authorized HealthVerse records.'}
            </p>
          </div>
          <label className="hv-scope-select">
            <span>Patient</span>
            <select value={selectedPid} onChange={(e) => { setSelectedPid(e.target.value); setAiResult(null); }}>
              {patients.map((p) => (
                <option key={p.patient_id} value={p.patient_id}>{p.full_name} ({p.patient_code})</option>
              ))}
            </select>
          </label>
        </div>
        {notice && <div className="hv-banner-ok">{notice}</div>}
        {mode === 'records' && selectedPid && (
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!uploadFile) return;
              const fd = new FormData();
              fd.append('file', uploadFile);
              fd.append('category', uploadCategory);
              const created = await call<DoctorReport>(`/doctor/patients/${encodeURIComponent(selectedPid)}/records/upload`, {
                method: 'POST',
                body: fd,
                form: true,
              });
              if (created) {
                setUploadFile(null);
                setNotice(`Uploaded "${created.name}" to shared patient medical records.`);
                setReports((prev) => [created, ...prev]);
                setSelectedReport(created);
              }
            }}
            style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', marginTop: 12, paddingTop: 12, borderTop: '1px solid #e2e8f0' }}
          >
            <strong style={{ fontSize: 13 }}>Upload Report for Patient:</strong>
            <select value={uploadCategory} onChange={(e) => setUploadCategory(e.target.value)}>
              <option value="Doctor-Uploaded Documents">Doctor-Uploaded Documents</option>
              <option value="Blood Reports">Blood Reports</option>
              <option value="X-ray Reports">X-ray Reports</option>
              <option value="MRI Reports">MRI Reports</option>
              <option value="Consultation Documents">Consultation Documents</option>
            </select>
            <input type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={(e) => setUploadFile(e.target.files?.[0] || null)} />
            <button type="submit" className="hv-btn hv-btn-primary hv-btn-xs" disabled={!uploadFile}>Upload to Shared Records</button>
          </form>
        )}
      </article>

      {mode === 'records' ? (
        <div className="hv-two-col">
          <article className="hv-card">
            <div className="hv-card-head">
              <div>
                <h3><FileText size={16} className="hv-inline-icon" /> Original Document Viewer</h3>
                <p>{selectedReport?.name || 'Select a report'}</p>
              </div>
              {pdfUrl && (
                <a className="hv-btn hv-btn-xs hv-btn-secondary" href={pdfUrl} download={selectedReport?.name || 'report.pdf'}>
                  <Download size={13} /> Download PDF
                </a>
              )}
            </div>
            <div className="hv-action-row" style={{ marginBottom: 12 }}>
              {reports.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  className={`hv-btn hv-btn-xs ${selectedReport?.id === r.id ? 'hv-btn-primary' : 'hv-btn-secondary'}`}
                  onClick={() => setSelectedReport(r)}
                >
                  {r.name}
                </button>
              ))}
            </div>
            {pdfUrl ? (
              <iframe title="Original Patient Report PDF" src={pdfUrl} style={{ width: '100%', height: 420, border: '1px solid #cbd5e1', borderRadius: 10 }} />
            ) : (
              <EmptyState title="Select a patient PDF report" description="Uploaded PDFs from the Patient Portal display inline here." />
            )}
          </article>

          <article className="hv-card">
            <div className="hv-card-head">
              <div>
                <h3><ClipboardList size={16} className="hv-inline-icon" /> Extracted Values &amp; Clinician Review</h3>
                <p>Compare extracted metrics with the PDF before verifying</p>
              </div>
              {selectedReport && <StatusBadge status={selectedReport.review_status || (selectedReport.labs_verified ? 'reviewed' : 'pending_review')} />}
            </div>
            {selectedReport?.extracted_labs?.length ? (
              <div className="hv-table-wrap" style={{ marginBottom: 16 }}>
                <table className="hv-table">
                  <thead><tr><th>Parameter</th><th>Value</th><th>Unit</th><th>Page</th></tr></thead>
                  <tbody>
                    {selectedReport.extracted_labs.map((l, idx) => (
                      <tr key={idx}>
                        <td><strong>{l.label || l.code}</strong></td>
                        <td>{l.value}</td>
                        <td>{l.unit}</td>
                        <td>p.{l.page}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="hv-muted">No structured labs auto-extracted; review the original PDF on the left.</p>
            )}

            <form onSubmit={saveReview} className="hv-form-grid">
              <label className="hv-col-span-2">
                Review Status
                <select value={reviewStatus} onChange={(e) => setReviewStatus(e.target.value)}>
                  <option value="reviewed">Reviewed (Verify Labs)</option>
                  <option value="follow_up_required">Follow-up Required</option>
                  <option value="pending_review">Pending Doctor Review</option>
                  <option value="ai_analysed">AI Analysed</option>
                </select>
              </label>
              <label className="hv-col-span-2">
                Doctor Comments
                <textarea rows={2} value={reviewComment} onChange={(e) => setReviewComment(e.target.value)} placeholder="Clinical interpretation notes..." />
              </label>
              <div className="hv-col-span-2">
                <button type="submit" className="hv-btn hv-btn-teal" disabled={!selectedReport}>
                  <CheckCircle2 size={15} /> Save Clinician Review
                </button>
              </div>
            </form>
          </article>
        </div>
      ) : (
        <div className="hv-two-col">
          <article className="hv-card">
            <div className="hv-card-head">
              <div>
                <h3><FileSearch size={16} className="hv-inline-icon" /> Select Source Reports</h3>
                <p>Choose one or multiple reports for analysis &amp; comparison</p>
              </div>
            </div>
            {reports.length ? (
              <div className="hv-stack-md">
                {reports.map((r) => {
                  const checked = selectedReportIds.includes(r.id);
                  return (
                    <label key={r.id} className="hv-queue-mini" style={{ cursor: 'pointer' }}>
                      <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) =>
                            setSelectedReportIds((prev) =>
                              e.target.checked ? [...prev, r.id] : prev.filter((id) => id !== r.id),
                            )
                          }
                        />
                        <strong>{r.name}</strong>
                      </span>
                      <small>{new Date(r.uploaded_at).toLocaleDateString()}</small>
                    </label>
                  );
                })}
              </div>
            ) : (
              <p className="hv-muted">No uploaded reports for this patient; Passport summary &amp; HealthTwin risks remain available.</p>
            )}

            <div className="hv-action-row" style={{ marginTop: 16 }}>
              <button type="button" className="hv-btn hv-btn-primary" disabled={aiBusy} onClick={() => void runAiAction('summary')}>
                <Sparkles size={15} /> Patient AI Summary
              </button>
              <button type="button" className="hv-btn hv-btn-teal" disabled={aiBusy || !selectedReportIds.length} onClick={() => void runAiAction('compare')}>
                <GitCompare size={15} /> Compare Selected ({selectedReportIds.length})
              </button>
              <button type="button" className="hv-btn hv-btn-secondary" disabled={aiBusy} onClick={() => void runAiAction('risks')}>
                <Activity size={15} /> Risk Insights
              </button>
            </div>
          </article>

          <article className="hv-card">
            <div className="hv-card-head">
              <div>
                <h3><Bot size={16} className="hv-inline-icon" /> Ask AI About Patient</h3>
                <p>Strictly grounded in authorized reports &amp; Health Passport</p>
              </div>
              <span className="hv-badge hv-badge-amber">Requires Doctor Review</span>
            </div>
            <div className="hv-action-row" style={{ marginBottom: 10 }}>
              {[
                'Summarise this patient’s recent blood reports.',
                'Which medical information is missing?',
                'What medications are documented?',
              ].map((preset) => (
                <button key={preset} type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => setQuestion(preset)}>
                  {preset}
                </button>
              ))}
            </div>
            <div className="hv-map-search-row" style={{ marginBottom: 14 }}>
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask a grounded clinical question..."
                style={{ flex: 1 }}
              />
              <button type="button" className="hv-btn hv-btn-primary" disabled={aiBusy || !question.trim()} onClick={() => void runAiAction('ask')}>
                <Send size={14} /> {aiBusy ? 'Analysing...' : 'Ask AI'}
              </button>
            </div>

            {aiResult ? (
              <div className="hv-role-card">
                <div className="hv-role-card-head">
                  <strong>AI Decision-Support Output</strong>
                  <span className="hv-chip">Doctor Review Required</span>
                </div>
                {'summary' in aiResult && <p style={{ margin: '6px 0' }}>{String(aiResult.summary)}</p>}
                {'answer' in aiResult && <p style={{ margin: '6px 0' }}>{String(aiResult.answer)}</p>}
                {'observations' in aiResult && Array.isArray(aiResult.observations) && (
                  <div className="hv-table-wrap" style={{ marginTop: 8 }}>
                    <table className="hv-table">
                      <thead><tr><th>Parameter</th><th>Previous</th><th>Latest</th><th>Observation</th></tr></thead>
                      <tbody>
                        {(aiResult.observations as Array<{ field: string; previousValue: unknown; latestValue: unknown; observation: string }>).map((o, i) => (
                          <tr key={i}>
                            <td>{o.field}</td>
                            <td>{String(o.previousValue ?? '—')}</td>
                            <td>{String(o.latestValue ?? '—')}</td>
                            <td>{o.observation}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {'risks' in aiResult && (
                  <pre style={{ fontSize: '0.78rem', background: '#fff', padding: 10, borderRadius: 8 }}>{JSON.stringify(aiResult.risks, null, 2)}</pre>
                )}
                <small className="hv-muted" style={{ marginTop: 8 }}>
                  {String(aiResult.disclaimer || 'AI output is a suggestion derived strictly from authorized records and does not diagnose or prescribe.')}
                </small>
              </div>
            ) : (
              <EmptyState title="Ready to analyse authorized records" description="Click Patient AI Summary, Compare Selected, Risk Insights, or Ask AI." />
            )}
          </article>
        </div>
      )}
    </div>
  );
}
