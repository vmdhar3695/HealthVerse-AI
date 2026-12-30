import {
  Activity,
  BarChart3,
  Bell,
  CalendarClock,
  CalendarPlus,
  CheckCircle2,
  Download,
  FilePlus2,
  Lock,
  Pill,
  Plus,
  Save,
  ShieldCheck,
  Stethoscope,
  Trash2,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { API_BASE } from '../../../api/client';
import { firebaseAuth } from '../../../api/firebase';
import { EmptyState, KpiCard, LoadingSection, ModalDrawer, StatusBadge } from '../../administration/components/AdminUI';
import type {
  DoctorCall,
  DoctorConsultation,
  DoctorFollowUp,
  DoctorPatientSummary,
  DoctorPrescription,
  DoctorProfile,
} from '../types';

export function DoctorConsultationsView({
  initialPatientId = '',
  initialAppointmentId = '',
  call,
  selectedHospitalId,
  onNavigate,
}: {
  initialPatientId?: string;
  initialAppointmentId?: string;
  call: DoctorCall;
  selectedHospitalId: string;
  onNavigate: (tab: string) => void;
}) {
  const [loading, setLoading] = useState(true);
  const [patients, setPatients] = useState<DoctorPatientSummary[]>([]);
  const [consultations, setConsultations] = useState<DoctorConsultation[]>([]);
  const [activeConsult, setActiveConsult] = useState<DoctorConsultation | null>(null);
  const [patientId, setPatientId] = useState(initialPatientId);
  const [appointmentId, setAppointmentId] = useState(initialAppointmentId);
  const [chiefComplaint, setChiefComplaint] = useState('');
  const [symptomsText, setSymptomsText] = useState('');
  const [bp, setBp] = useState('120/80');
  const [hr, setHr] = useState('76');
  const [temp, setTemp] = useState('36.8');
  const [spo2, setSpo2] = useState('98');
  const [examination, setExamination] = useState('');
  const [diagnosisText, setDiagnosisText] = useState('');
  const [treatmentPlan, setTreatmentPlan] = useState('');
  const [notes, setNotes] = useState('');
  const [addendumNote, setAddendumNote] = useState('');
  const [notice, setNotice] = useState('');

  async function refresh() {
    setLoading(true);
    const scope = selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';
    const [pts, list] = await Promise.all([
      call<DoctorPatientSummary[]>(`/doctor/patients${scope}`),
      call<DoctorConsultation[]>('/doctor/consultations'),
    ]);
    if (pts) {
      setPatients(pts);
      if (!patientId && !initialPatientId && pts[0]) setPatientId(pts[0].patient_id);
    }
    if (list) setConsultations(list);
    setLoading(false);
  }

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedHospitalId]);

  useEffect(() => {
    if (initialPatientId) setPatientId(initialPatientId);
    if (initialAppointmentId) setAppointmentId(initialAppointmentId);
  }, [initialPatientId, initialAppointmentId]);

  function loadConsultIntoEditor(c: DoctorConsultation) {
    setActiveConsult(c);
    setPatientId(c.patient_id);
    setAppointmentId(c.appointment_id || '');
    setChiefComplaint(c.chief_complaint || '');
    setSymptomsText((c.symptoms || []).join(', '));
    setBp(String(c.vitals?.bloodPressure || '120/80'));
    setHr(String(c.vitals?.heartRate || '76'));
    setTemp(String(c.vitals?.temperature || '36.8'));
    setSpo2(String(c.vitals?.oxygenSaturation || '98'));
    setExamination(c.examination || '');
    setDiagnosisText((c.diagnosis || []).join(', '));
    setTreatmentPlan(c.treatment_plan || '');
    setNotes(c.notes || '');
  }

  async function saveDraft(ev: React.FormEvent) {
    ev.preventDefault();
    const payload = {
      patientId,
      appointmentId,
      hospitalId: selectedHospitalId,
      chiefComplaint,
      symptoms: symptomsText.split(',').map((s) => s.trim()).filter(Boolean),
      vitals: { bloodPressure: bp, heartRate: Number(hr) || 76, temperature: Number(temp) || 36.8, oxygenSaturation: Number(spo2) || 98 },
      examination,
      diagnosis: diagnosisText.split(',').map((s) => s.trim()).filter(Boolean),
      treatmentPlan,
      notes,
    };

    if (activeConsult && activeConsult.status === 'DRAFT') {
      const updated = await call<DoctorConsultation>(`/doctor/consultations/${activeConsult.id}`, { method: 'PATCH', body: payload });
      if (updated) {
        setActiveConsult(updated);
        setNotice('Consultation draft saved.');
        await refresh();
      }
      return;
    }

    const created = await call<DoctorConsultation>('/doctor/consultations', { method: 'POST', body: payload });
    if (created) {
      setActiveConsult(created);
      setNotice('Consultation started & saved as DRAFT.');
      await refresh();
    }
  }

  async function finaliseConsult() {
    if (!activeConsult) return;
    const fin = await call<DoctorConsultation>(`/doctor/consultations/${activeConsult.id}/finalise`, { method: 'POST' });
    if (fin) {
      setActiveConsult(fin);
      setNotice('Consultation FINALISED and synced to Patient Passport, Appointment & Queue.');
      await refresh();
    }
  }

  async function submitAddendum(ev: React.FormEvent) {
    ev.preventDefault();
    if (!activeConsult || !addendumNote.trim()) return;
    const res = await call<DoctorConsultation>(`/doctor/consultations/${activeConsult.id}/addendum`, {
      method: 'POST',
      body: { note: addendumNote, reason: 'Post-finalisation clinical addendum' },
    });
    if (res) {
      setActiveConsult(res);
      setAddendumNote('');
      setNotice('Clinical addendum appended cleanly with audit trail.');
      await refresh();
    }
  }

  if (loading) return <LoadingSection label="Loading consultation workspace..." />;

  const currentPatient = patients.find((p) => p.patient_id === patientId);
  const isLocked = activeConsult && activeConsult.status !== 'DRAFT';

  return (
    <div className="hv-stack-md">
      {notice && <div className="hv-banner-ok">{notice}</div>}
      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3><Stethoscope size={16} className="hv-inline-icon" /> Clinical Consultation Workspace</h3>
              <p>{activeConsult ? `Record ${activeConsult.id.slice(0, 8)} (${activeConsult.status})` : 'New consultation session'}</p>
            </div>
            {activeConsult && (
              <button
                type="button"
                className="hv-btn hv-btn-xs hv-btn-secondary"
                onClick={() => {
                  setActiveConsult(null);
                  setChiefComplaint('');
                  setSymptomsText('');
                  setExamination('');
                  setDiagnosisText('');
                  setTreatmentPlan('');
                  setNotes('');
                }}
              >
                New Draft
              </button>
            )}
          </div>

          <form onSubmit={saveDraft} className="hv-form-grid">
            <label className="hv-col-span-2">
              Patient *
              <select value={patientId} onChange={(e) => setPatientId(e.target.value)} disabled={Boolean(activeConsult)} required>
                {patients.map((p) => (
                  <option key={p.patient_id} value={p.patient_id}>{p.full_name} ({p.patient_code})</option>
                ))}
              </select>
            </label>

            {currentPatient && (
              <div className="hv-col-span-2 hv-privacy-banner" style={{ marginBottom: 4 }}>
                <ShieldCheck size={15} />
                <span>
                  {currentPatient.full_name} · {currentPatient.age ?? '—'} yrs · {currentPatient.gender} ·{' '}
                  {currentPatient.has_consent ? 'Consent granted for medical records' : 'Consent not yet granted'}
                </span>
              </div>
            )}

            <label className="hv-col-span-2">
              Chief Complaint *
              <input required disabled={Boolean(isLocked)} value={chiefComplaint} onChange={(e) => setChiefComplaint(e.target.value)} placeholder="Primary reason for consultation..." />
            </label>
            <label className="hv-col-span-2">
              Symptoms (comma-separated)
              <input disabled={Boolean(isLocked)} value={symptomsText} onChange={(e) => setSymptomsText(e.target.value)} placeholder="Fever, Fatigue, Headache" />
            </label>
            <label>Blood Pressure <input disabled={Boolean(isLocked)} value={bp} onChange={(e) => setBp(e.target.value)} /></label>
            <label>Heart Rate (bpm) <input disabled={Boolean(isLocked)} value={hr} onChange={(e) => setHr(e.target.value)} /></label>
            <label>Temperature (°C) <input disabled={Boolean(isLocked)} value={temp} onChange={(e) => setTemp(e.target.value)} /></label>
            <label>SpO2 (%) <input disabled={Boolean(isLocked)} value={spo2} onChange={(e) => setSpo2(e.target.value)} /></label>
            <label className="hv-col-span-2">
              Clinical Examination Findings
              <textarea rows={2} disabled={Boolean(isLocked)} value={examination} onChange={(e) => setExamination(e.target.value)} placeholder="Physical exam observations..." />
            </label>
            <label className="hv-col-span-2">
              Doctor Diagnosis (comma-separated)
              <input disabled={Boolean(isLocked)} value={diagnosisText} onChange={(e) => setDiagnosisText(e.target.value)} placeholder="Doctor-entered diagnosis..." />
            </label>
            <label className="hv-col-span-2">
              Treatment Plan &amp; Follow-up Advice
              <textarea rows={2} disabled={Boolean(isLocked)} value={treatmentPlan} onChange={(e) => setTreatmentPlan(e.target.value)} placeholder="Lifestyle guidance, tests ordered, clinical plan..." />
            </label>
            <label className="hv-col-span-2">
              Consultation Notes
              <textarea rows={2} disabled={Boolean(isLocked)} value={notes} onChange={(e) => setNotes(e.target.value)} />
            </label>

            {!isLocked && (
              <div className="hv-col-span-2 hv-wizard-footer">
                <button type="submit" className="hv-btn hv-btn-primary" disabled={!patientId}>
                  <Save size={15} /> {activeConsult ? 'Update Draft' : 'Save Draft'}
                </button>
                {activeConsult && (
                  <button type="button" className="hv-btn hv-btn-teal" onClick={() => void finaliseConsult()}>
                    <CheckCircle2 size={15} /> Finalise Consultation
                  </button>
                )}
              </div>
            )}
          </form>

          {isLocked && (
            <form onSubmit={submitAddendum} className="hv-form-grid" style={{ marginTop: 16, paddingTop: 14, borderTop: '1px dashed #cbd5e1' }}>
              <label className="hv-col-span-2">
                <Lock size={13} className="hv-inline-icon" /> Record is FINALISED (Immutable). Append Clinical Addendum:
                <textarea rows={2} required value={addendumNote} onChange={(e) => setAddendumNote(e.target.value)} placeholder="Add correction or follow-up amendment..." />
              </label>
              <div className="hv-col-span-2 hv-action-row">
                <button type="submit" className="hv-btn hv-btn-secondary"><FilePlus2 size={14} /> Append Addendum</button>
                <button type="button" className="hv-btn hv-btn-primary" onClick={() => onNavigate('prescriptions')}><Pill size={14} /> Create Prescription</button>
              </div>
            </form>
          )}
        </article>

        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Consultation History ({consultations.length})</h3>
              <p>Click any consultation to view, resume draft, or record addendum</p>
            </div>
          </div>
          {consultations.length ? (
            <div className="hv-queue-list">
              {consultations.map((c) => (
                <button key={c.id} type="button" className="hv-queue-card" style={{ textAlign: 'left', cursor: 'pointer' }} onClick={() => loadConsultIntoEditor(c)}>
                  <div>
                    <strong>{c.chief_complaint || 'Clinical Consultation'}</strong>
                    <small>{new Date(c.created_at).toLocaleString()} · Diagnosis: {c.diagnosis.join(', ') || 'Draft'}</small>
                  </div>
                  <StatusBadge status={c.status} />
                </button>
              ))}
            </div>
          ) : (
            <EmptyState title="No consultations yet" description="Select a patient on the left and save a consultation draft." />
          )}
        </article>
      </div>
    </div>
  );
}

export function DoctorPrescriptionsAndFollowUpsView({
  mode,
  call,
  selectedHospitalId,
}: {
  mode: 'prescriptions' | 'follow-ups';
  call: DoctorCall;
  selectedHospitalId: string;
}) {
  const [loading, setLoading] = useState(true);
  const [patients, setPatients] = useState<DoctorPatientSummary[]>([]);
  const [prescriptions, setPrescriptions] = useState<DoctorPrescription[]>([]);
  const [followUps, setFollowUps] = useState<DoctorFollowUp[]>([]);
  const [rxModal, setRxModal] = useState(false);
  const [fuModal, setFuModal] = useState(false);
  const [notice, setNotice] = useState('');

  // Prescription form
  const [rxPatientId, setRxPatientId] = useState('');
  const [rxNotes, setRxNotes] = useState('');
  const [medicines, setMedicines] = useState([
    { name: '', dosage: '', frequency: 'Twice daily', duration: '5 days', route: 'Oral', instructions: 'After food' },
  ]);

  // Follow-up form
  const [fuPatientId, setFuPatientId] = useState('');
  const [fuDate, setFuDate] = useState('');
  const [fuReason, setFuReason] = useState('');
  const [fuPriority, setFuPriority] = useState<'normal' | 'urgent'>('normal');
  const [fuType, setFuType] = useState<'in-person' | 'online'>('in-person');
  const [fuLinkModal, setFuLinkModal] = useState<DoctorFollowUp | null>(null);
  const [fuSlotTime, setFuSlotTime] = useState('');

  async function refresh() {
    setLoading(true);
    const scope = selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';
    const [pts, rxs, fus] = await Promise.all([
      call<DoctorPatientSummary[]>(`/doctor/patients${scope}`),
      mode === 'prescriptions' ? call<DoctorPrescription[]>('/doctor/prescriptions') : Promise.resolve(null),
      mode === 'follow-ups' ? call<DoctorFollowUp[]>('/doctor/follow-ups') : Promise.resolve(null),
    ]);
    if (pts) {
      setPatients(pts);
      if (!rxPatientId && pts[0]) setRxPatientId(pts[0].patient_id);
      if (!fuPatientId && pts[0]) setFuPatientId(pts[0].patient_id);
    }
    if (rxs) setPrescriptions(rxs);
    if (fus) setFollowUps(fus);
    setLoading(false);
  }

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, selectedHospitalId]);

  async function createRx(ev: React.FormEvent) {
    ev.preventDefault();
    const pat = patients.find((p) => p.patient_id === rxPatientId);
    const validMeds = medicines.filter((m) => m.name.trim());
    const res = await call<DoctorPrescription>('/doctor/prescriptions', {
      method: 'POST',
      body: {
        patientId: rxPatientId,
        patientName: pat?.full_name || '',
        hospitalId: selectedHospitalId,
        medicines: validMeds,
        notes: rxNotes,
      },
    });
    if (res) {
      setRxModal(false);
      setRxNotes('');
      setMedicines([{ name: '', dosage: '', frequency: 'Twice daily', duration: '5 days', route: 'Oral', instructions: '' }]);
      setNotice(`Prescription ${res.id} saved as DRAFT.`);
      await refresh();
    }
  }

  async function finaliseRx(id: string) {
    const res = await call(`/doctor/prescriptions/${encodeURIComponent(id)}/finalise`, { method: 'POST' });
    if (res) {
      setNotice(`Prescription ${id} finalised & published to Patient Health Passport!`);
      await refresh();
    }
  }

  async function downloadRxPdf(id: string) {
    const token = await firebaseAuth?.currentUser?.getIdToken();
    const resp = await fetch(`${API_BASE}/doctor/prescriptions/${encodeURIComponent(id)}/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) return;
    const url = URL.createObjectURL(await resp.blob());
    const a = document.createElement('a');
    a.href = url;
    a.download = `${id}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function createFollowUp(ev: React.FormEvent) {
    ev.preventDefault();
    const pat = patients.find((p) => p.patient_id === fuPatientId);
    const res = await call<DoctorFollowUp>('/doctor/follow-ups', {
      method: 'POST',
      body: {
        patientId: fuPatientId,
        patientName: pat?.full_name || '',
        hospitalId: selectedHospitalId,
        followUpDate: fuDate,
        reason: fuReason,
        priority: fuPriority,
        appointmentType: fuType,
      },
    });
    if (res) {
      setFuModal(false);
      setFuReason('');
      setNotice('Follow-up scheduled.');
      await refresh();
    }
  }

  async function bookLinkedFollowUp(ev: React.FormEvent) {
    ev.preventDefault();
    if (!fuLinkModal || !fuSlotTime) return;
    const res = await call(`/doctor/follow-ups/${encodeURIComponent(fuLinkModal.id)}/appointment`, {
      method: 'POST',
      body: { scheduled_at: new Date(fuSlotTime).toISOString() },
    });
    if (res) {
      setFuLinkModal(null);
      setNotice('Follow-up appointment booked in shared Admin/Patient/Doctor calendar!');
      await refresh();
    }
  }

  if (loading) return <LoadingSection label={`Loading ${mode}...`} />;

  if (mode === 'prescriptions') {
    return (
      <div className="hv-stack-md">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3><Pill size={16} className="hv-inline-icon" /> Prescriptions &amp; PDF Generation</h3>
              <p>Finalised prescriptions automatically publish to Patient Health Passport &amp; generate official PDFs.</p>
            </div>
            <button type="button" className="hv-btn hv-btn-primary" onClick={() => setRxModal(true)} disabled={!patients.length}>
              <Plus size={16} /> New Prescription
            </button>
          </div>
          {notice && <div className="hv-banner-ok">{notice}</div>}
          {prescriptions.length ? (
            <div className="hv-table-wrap">
              <table className="hv-table">
                <thead><tr><th>Rx ID</th><th>Patient</th><th>Medicines</th><th>Status</th><th>Actions</th></tr></thead>
                <tbody>
                  {prescriptions.map((rx) => (
                    <tr key={rx.id}>
                      <td><code>{rx.id}</code></td>
                      <td>{rx.patient_name || rx.patient_id.slice(-8)}</td>
                      <td>
                        {rx.medicines.map((m, i) => (
                          <small key={i} className="hv-cell-sub">• {m.name} {m.dosage} ({m.frequency}, {m.duration})</small>
                        ))}
                      </td>
                      <td><StatusBadge status={rx.status} /></td>
                      <td>
                        <div className="hv-action-row">
                          {rx.status === 'DRAFT' && (
                            <button type="button" className="hv-btn hv-btn-xs hv-btn-teal" onClick={() => void finaliseRx(rx.id)}>
                              Finalise
                            </button>
                          )}
                          <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => void downloadRxPdf(rx.id)}>
                            <Download size={12} /> PDF
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No prescriptions yet" description="Create a multi-medicine prescription for an assigned patient." actionLabel={patients.length ? 'New Prescription' : undefined} onAction={() => setRxModal(true)} />
          )}
        </article>

        <ModalDrawer open={rxModal} title="Create Prescription" subtitle="Multi-medicine draft before final clinician sign-off" onClose={() => setRxModal(false)}>
          <form onSubmit={createRx} className="hv-form-grid">
            <label className="hv-col-span-2">
              Patient *
              <select value={rxPatientId} onChange={(e) => setRxPatientId(e.target.value)} required>
                {patients.map((p) => <option key={p.patient_id} value={p.patient_id}>{p.full_name} ({p.patient_code})</option>)}
              </select>
            </label>
            {medicines.map((med, idx) => (
              <div key={idx} className="hv-col-span-2 hv-role-card">
                <div className="hv-role-card-head">
                  <strong>Medicine #{idx + 1}</strong>
                  {medicines.length > 1 && (
                    <button type="button" className="hv-icon-btn" onClick={() => setMedicines(medicines.filter((_, i) => i !== idx))}>
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
                <div className="hv-form-grid">
                  <label>Name * <input required value={med.name} onChange={(e) => setMedicines(medicines.map((m, i) => i === idx ? { ...m, name: e.target.value } : m))} placeholder="Medicine name" /></label>
                  <label>Dosage <input value={med.dosage} onChange={(e) => setMedicines(medicines.map((m, i) => i === idx ? { ...m, dosage: e.target.value } : m))} placeholder="500 mg" /></label>
                  <label>Frequency <input value={med.frequency} onChange={(e) => setMedicines(medicines.map((m, i) => i === idx ? { ...m, frequency: e.target.value } : m))} /></label>
                  <label>Duration <input value={med.duration} onChange={(e) => setMedicines(medicines.map((m, i) => i === idx ? { ...m, duration: e.target.value } : m))} /></label>
                </div>
              </div>
            ))}
            <div className="hv-col-span-2">
              <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => setMedicines([...medicines, { name: '', dosage: '', frequency: 'Once daily', duration: '7 days', route: 'Oral', instructions: '' }])}>
                + Add Another Medicine
              </button>
            </div>
            <label className="hv-col-span-2">Instructions / Notes <textarea rows={2} value={rxNotes} onChange={(e) => setRxNotes(e.target.value)} /></label>
            <div className="hv-col-span-2 hv-wizard-footer"><button type="submit" className="hv-btn hv-btn-primary">Save Draft Prescription</button></div>
          </form>
        </ModalDrawer>
      </div>
    );
  }

  return (
    <div className="hv-stack-md">
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3><CalendarClock size={16} className="hv-inline-icon" /> Follow-up Management</h3>
            <p>Schedule follow-ups &amp; convert directly into shared Patient/Admin/Doctor appointments</p>
          </div>
          <button type="button" className="hv-btn hv-btn-primary" onClick={() => setFuModal(true)} disabled={!patients.length}>
            <Plus size={16} /> Schedule Follow-up
          </button>
        </div>
        {notice && <div className="hv-banner-ok">{notice}</div>}
        {followUps.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead><tr><th>Patient</th><th>Follow-up Date</th><th>Reason</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                {followUps.map((f) => (
                  <tr key={f.id}>
                    <td><strong>{f.patient_name || f.patient_id.slice(-8)}</strong></td>
                    <td>{f.follow_up_date}</td>
                    <td>{f.reason}</td>
                    <td><StatusBadge status={f.is_overdue ? 'overdue' : f.status} /></td>
                    <td>
                      <div className="hv-action-row">
                        {!f.linked_appointment_id && f.status !== 'completed' && (
                          <button type="button" className="hv-btn hv-btn-xs hv-btn-primary" onClick={() => setFuLinkModal(f)}>
                            <CalendarPlus size={12} /> Book Slot
                          </button>
                        )}
                        {f.status !== 'completed' && (
                          <button type="button" className="hv-btn hv-btn-xs hv-btn-teal" onClick={async () => { await call(`/doctor/follow-ups/${f.id}/complete`, { method: 'PATCH' }); await refresh(); }}>
                            Complete
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="No follow-ups queued" description="Schedule patient follow-ups and create linked appointments." actionLabel={patients.length ? 'Schedule Follow-up' : undefined} onAction={() => setFuModal(true)} />
        )}
      </article>

      <ModalDrawer open={fuModal} title="Schedule Patient Follow-up" onClose={() => setFuModal(false)}>
        <form onSubmit={createFollowUp} className="hv-form-grid">
          <label className="hv-col-span-2">
            Patient *
            <select value={fuPatientId} onChange={(e) => setFuPatientId(e.target.value)} required>
              {patients.map((p) => <option key={p.patient_id} value={p.patient_id}>{p.full_name} ({p.patient_code})</option>)}
            </select>
          </label>
          <label>Target Date * <input type="date" required value={fuDate} onChange={(e) => setFuDate(e.target.value)} /></label>
          <label>Priority <select value={fuPriority} onChange={(e) => setFuPriority(e.target.value as 'normal' | 'urgent')}><option value="normal">Normal</option><option value="urgent">Urgent</option></select></label>
          <label>Type <select value={fuType} onChange={(e) => setFuType(e.target.value as 'in-person' | 'online')}><option value="in-person">In-Person</option><option value="online">Online</option></select></label>
          <label className="hv-col-span-2">Reason * <input required value={fuReason} onChange={(e) => setFuReason(e.target.value)} placeholder="Review repeat blood sugar report..." /></label>
          <div className="hv-col-span-2 hv-wizard-footer"><button type="submit" className="hv-btn hv-btn-primary">Create Follow-up</button></div>
        </form>
      </ModalDrawer>

      <ModalDrawer open={Boolean(fuLinkModal)} title="Book Shared Follow-up Appointment" onClose={() => setFuLinkModal(null)}>
        <form onSubmit={bookLinkedFollowUp} className="hv-form-grid">
          <label className="hv-col-span-2">Date &amp; Time * <input type="datetime-local" required value={fuSlotTime} onChange={(e) => setFuSlotTime(e.target.value)} /></label>
          <div className="hv-col-span-2 hv-wizard-footer"><button type="submit" className="hv-btn hv-btn-teal">Create Shared Appointment</button></div>
        </form>
      </ModalDrawer>
    </div>
  );
}

export function DoctorScheduleAdminSyncView({
  mode,
  call,
  selectedHospitalId,
}: {
  mode: 'schedule' | 'notifications' | 'analytics' | 'profile';
  call: DoctorCall;
  selectedHospitalId: string;
}) {
  const [loading, setLoading] = useState(true);
  const [schedData, setSchedData] = useState<{
    schedules: { id: string; day_of_week: string; start_time: string; end_time: string; slot_duration_min: number; room_number?: string; status: string }[];
    blocked_slots: { id: string; date: string; start_time: string; end_time: string; reason: string }[];
    leave_requests: { id: string; start_date: string; end_date: string; reason: string; status: string }[];
  } | null>(null);
  const [notifData, setNotifData] = useState<{ unread_count: number; notifications: { id: string; category: string; title: string; message: string; read: boolean; created_at: string }[] } | null>(null);
  const [analytics, setAnalytics] = useState<{
    appointments: { total: number; completed: number; cancelled: number; no_show: number };
    patients: { total_assigned: number; follow_ups_pending: number };
    consultations: { total: number; finalised: number; prescriptions_issued: number };
    trends: { date: string; appointments: number; consultations: number }[];
  } | null>(null);
  const [profile, setProfile] = useState<DoctorProfile | null>(null);
  const [notice, setNotice] = useState('');

  // Working hours + Leave request forms
  const [day, setDay] = useState('monday');
  const [startT, setStartT] = useState('09:00');
  const [endT, setEndT] = useState('13:00');
  const [leaveStart, setLeaveStart] = useState('');
  const [leaveEnd, setLeaveEnd] = useState('');
  const [leaveReason, setLeaveReason] = useState('');

  async function refresh() {
    setLoading(true);
    const scope = selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';
    if (mode === 'schedule') {
      const s = await call<typeof schedData>('/doctor/schedule');
      if (s) setSchedData(s);
    } else if (mode === 'notifications') {
      const n = await call<typeof notifData>('/doctor/notifications');
      if (n) setNotifData(n);
    } else if (mode === 'analytics') {
      const a = await call<typeof analytics>(`/doctor/analytics/overview${scope}`);
      if (a) setAnalytics(a);
    } else {
      const p = await call<DoctorProfile>('/doctor/profile');
      if (p) setProfile(p);
    }
    setLoading(false);
  }

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, selectedHospitalId]);

  if (loading) return <LoadingSection label={`Loading ${mode}...`} />;

  if (mode === 'notifications') {
    return (
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3><Bell size={16} className="hv-inline-icon" /> Notifications ({notifData?.unread_count ?? 0} unread)</h3>
            <p>Appointment bookings, report uploads, and Admin leave decisions</p>
          </div>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={async () => { await call('/doctor/notifications/read-all', { method: 'PATCH' }); await refresh(); }}>
            Mark All Read
          </button>
        </div>
        {notifData?.notifications?.length ? (
          <div className="hv-queue-list">
            {notifData.notifications.map((n) => (
              <div key={n.id} className="hv-queue-card">
                <div>
                  <strong>{n.title}</strong>
                  <small>{n.message}</small>
                </div>
                <div className="hv-action-row">
                  <StatusBadge status={n.read ? 'completed' : 'booked'} />
                  {!n.read && (
                    <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={async () => { await call(`/doctor/notifications/${n.id}/read`, { method: 'PATCH' }); await refresh(); }}>
                      Read
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState title="No notifications" description="Clinical and scheduling notifications appear here." />
        )}
      </article>
    );
  }

  if (mode === 'analytics') {
    const maxVal = Math.max(1, ...(analytics?.trends || []).map((t) => t.appointments + t.consultations));
    return (
      <div className="hv-stack-md">
        <div className="hv-kpi-grid">
          <KpiCard label="Total Appointments" value={analytics?.appointments.total ?? 0} hint={`${analytics?.appointments.completed ?? 0} completed`} icon={BarChart3} tone="blue" />
          <KpiCard label="Assigned Patients" value={analytics?.patients.total_assigned ?? 0} hint={`${analytics?.patients.follow_ups_pending ?? 0} follow-ups pending`} icon={Activity} tone="teal" />
          <KpiCard label="Consultations" value={analytics?.consultations.total ?? 0} hint={`${analytics?.consultations.finalised ?? 0} finalised`} icon={Stethoscope} tone="indigo" />
          <KpiCard label="Prescriptions Issued" value={analytics?.consultations.prescriptions_issued ?? 0} icon={Pill} tone="amber" />
        </div>
        <article className="hv-card">
          <div className="hv-card-head"><div><h3>7-Day Clinical Activity</h3><p>Appointments vs finalised consultations</p></div></div>
          <div className="hv-bar-timeline">
            {(analytics?.trends || []).map((d) => {
              const total = d.appointments + d.consultations;
              return (
                <div key={d.date} className="hv-timeline-col">
                  <span className="hv-timeline-count">{total}</span>
                  <div className="hv-timeline-track"><div className="hv-timeline-fill" style={{ height: `${Math.max(8, Math.round((total / maxVal) * 100))}%` }} /></div>
                  <small>{d.date.slice(5)}</small>
                </div>
              );
            })}
          </div>
        </article>
      </div>
    );
  }

  if (mode === 'profile' && profile) {
    return (
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>Doctor Profile &amp; Hospital Assignments</h3>
            <p>Verification &amp; license status managed by your Hospital Administrator</p>
          </div>
          <StatusBadge status={profile.verification_status} />
        </div>
        {notice && <div className="hv-banner-ok">{notice}</div>}
        <form
          className="hv-form-grid"
          onSubmit={async (ev) => {
            ev.preventDefault();
            const res = await call<DoctorProfile>('/doctor/profile', {
              method: 'PATCH',
              body: { full_name: profile.full_name, phone: profile.phone, bio: profile.bio },
            });
            if (res) {
              setProfile(res);
              setNotice('Profile saved.');
            }
          }}
        >
          <label>Full Name <input value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} /></label>
          <label>Email <input disabled value={profile.email} /></label>
          <label>Phone <input value={profile.phone || ''} onChange={(e) => setProfile({ ...profile, phone: e.target.value })} /></label>
          <label>Specialization <input disabled value={profile.specialization} /></label>
          <label>Qualification <input disabled value={profile.qualification} /></label>
          <label>Medical Reg. Number <input disabled value={profile.license_number || 'Pending verification'} /></label>
          <label className="hv-col-span-2">Biography <textarea rows={2} value={profile.bio || ''} onChange={(e) => setProfile({ ...profile, bio: e.target.value })} /></label>
          <div className="hv-col-span-2 hv-wizard-footer"><button type="submit" className="hv-btn hv-btn-primary">Save Profile</button></div>
        </form>
      </article>
    );
  }

  return (
    <div className="hv-stack-md">
      {notice && <div className="hv-banner-ok">{notice}</div>}
      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head"><div><h3>Working Hours &amp; Cross-Hospital Sync</h3><p>Updates prevent overlaps and publish to Admin &amp; Patient portals</p></div></div>
          <form
            className="hv-form-grid"
            onSubmit={async (ev) => {
              ev.preventDefault();
              const res = await call('/doctor/schedule/working-hours', {
                method: 'PATCH',
                body: { hospital_id: selectedHospitalId || undefined, day_of_week: day, start_time: startT, end_time: endT },
              });
              if (res) {
                setNotice(`Updated working hours for ${day}.`);
                await refresh();
              }
            }}
          >
            <label>
              Day
              <select value={day} onChange={(e) => setDay(e.target.value)}>
                {['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'].map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
            </label>
            <label>Start <input type="time" value={startT} onChange={(e) => setStartT(e.target.value)} /></label>
            <label>End <input type="time" value={endT} onChange={(e) => setEndT(e.target.value)} /></label>
            <div className="hv-col-span-2"><button type="submit" className="hv-btn hv-btn-primary">Save Working Hours</button></div>
          </form>

          <div className="hv-queue-list" style={{ marginTop: 14 }}>
            {(schedData?.schedules || []).map((s) => (
              <div key={s.id} className="hv-queue-mini">
                <div><strong style={{ textTransform: 'capitalize' }}>{s.day_of_week}</strong> <span>{s.start_time} – {s.end_time}</span></div>
                <StatusBadge status={s.status} />
              </div>
            ))}
          </div>
        </article>

        <article className="hv-card">
          <div className="hv-card-head"><div><h3>Leave Requests (Admin Approval)</h3><p>Submitted requests notify Hospital Admin for approval</p></div></div>
          <form
            className="hv-form-grid"
            onSubmit={async (ev) => {
              ev.preventDefault();
              const res = await call('/doctor/leave-requests', {
                method: 'POST',
                body: { hospital_id: selectedHospitalId || undefined, start_date: leaveStart, end_date: leaveEnd, reason: leaveReason },
              });
              if (res) {
                setLeaveReason('');
                setNotice('Leave request sent to Hospital Admin.');
                await refresh();
              }
            }}
          >
            <label>Start Date * <input type="date" required value={leaveStart} onChange={(e) => setLeaveStart(e.target.value)} /></label>
            <label>End Date * <input type="date" required value={leaveEnd} onChange={(e) => setLeaveEnd(e.target.value)} /></label>
            <label className="hv-col-span-2">Reason <input value={leaveReason} onChange={(e) => setLeaveReason(e.target.value)} placeholder="Conference, personal leave..." /></label>
            <div className="hv-col-span-2"><button type="submit" className="hv-btn hv-btn-teal">Submit Leave Request</button></div>
          </form>

          <div className="hv-queue-list" style={{ marginTop: 14 }}>
            {(schedData?.leave_requests || []).map((l) => (
              <div key={l.id} className="hv-queue-mini">
                <div><strong>{l.start_date} → {l.end_date}</strong> <span>{l.reason || 'Leave'}</span></div>
                <StatusBadge status={l.status} />
              </div>
            ))}
          </div>
        </article>
      </div>
    </div>
  );
}
