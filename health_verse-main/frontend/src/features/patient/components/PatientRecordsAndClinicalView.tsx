import { Download, Eye, FileText, Pill, Stethoscope, Trash2, Upload, ZoomIn, ZoomOut } from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { API_BASE } from '../../../api/client';
import { firebaseAuth } from '../../../api/firebase';
import { EmptyState, LoadingSection, StatusBadge } from '../../administration/components/AdminUI';
import type { PatientCall, PatientConsultation, PatientPrescription, PatientRecord } from '../types';

const FALLBACK_CATEGORIES = [
  'Blood Reports', 'CBC Reports', 'Diabetes Reports', 'Thyroid Reports', 'Lipid Profiles',
  'Urine Reports', 'X-ray Reports', 'MRI Reports', 'CT Scan Reports', 'Prescriptions',
  'Consultation Documents', 'Doctor-Uploaded Documents', 'Other Medical Records',
];

export function PatientRecordsView({ call }: { call: PatientCall }) {
  const [records, setRecords] = useState<PatientRecord[]>([]);
  const [categories, setCategories] = useState<string[]>(FALLBACK_CATEGORIES);
  const [selectedCat, setSelectedCat] = useState('All Records');
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState('');

  // Upload form
  const [showUpload, setShowUpload] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [reportName, setReportName] = useState('');
  const [category, setCategory] = useState('Blood Reports');
  const [reportDate, setReportDate] = useState(new Date().toISOString().slice(0, 10));
  const [hospitalName, setHospitalName] = useState('');
  const [description, setDescription] = useState('');

  // Document viewer modal
  const [viewerRec, setViewerRec] = useState<PatientRecord | null>(null);
  const [viewerUrl, setViewerUrl] = useState('');
  const [viewerSummary, setViewerSummary] = useState<Record<string, unknown> | null>(null);
  const [zoom, setZoom] = useState(1);

  const load = useCallback(async () => {
    setLoading(true);
    const [cats, list] = await Promise.all([
      call<string[]>('/patient/records/categories'),
      call<PatientRecord[]>(`/patient/records${selectedCat !== 'All Records' ? `?category=${encodeURIComponent(selectedCat)}` : ''}`),
    ]);
    if (cats?.length) setCategories(cats);
    if (list) setRecords(list);
    setLoading(false);
  }, [call, selectedCat]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => () => { if (viewerUrl) URL.revokeObjectURL(viewerUrl); }, [viewerUrl]);

  async function handleUpload(ev: FormEvent) {
    ev.preventDefault();
    if (!file) return;
    const form = new FormData();
    form.append('file', file);
    form.append('report_name', reportName || file.name);
    form.append('category', category);
    form.append('report_date', reportDate);
    form.append('hospital_name', hospitalName);
    form.append('description', description);
    const res = await call<PatientRecord>('/patient/records/upload', { method: 'POST', body: form, form: true });
    if (res) {
      setNotice(`Uploaded "${res.name}" (${res.ai_status}).`);
      setShowUpload(false);
      setFile(null);
      setReportName('');
      setDescription('');
      await load();
    }
  }

  async function openViewer(rec: PatientRecord) {
    setViewerRec(rec);
    setZoom(1);
    setViewerSummary(null);
    if (viewerUrl) URL.revokeObjectURL(viewerUrl);
    setViewerUrl('');
    const token = await firebaseAuth?.currentUser?.getIdToken();
    const resp = await fetch(`${API_BASE}/patient/records/${encodeURIComponent(rec.id)}/file`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (resp.ok) {
      const blob = await resp.blob();
      setViewerUrl(URL.createObjectURL(blob));
    }
    const analysis = await call<{ summary?: Record<string, unknown> }>(`/patient/records/${encodeURIComponent(rec.id)}/analysis`);
    if (analysis?.summary) setViewerSummary(analysis.summary);
  }

  return (
    <div className="hv-stack-md">
      {notice && <div className="hv-banner-ok">{notice}</div>}
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>My Medical Records</h3>
            <p>Unified storage for your uploads and doctor-shared documents (PDF, JPG, PNG)</p>
          </div>
          <button type="button" className="hv-btn hv-btn-primary hv-btn-sm" onClick={() => setShowUpload(!showUpload)}>
            <Upload size={14} /> {showUpload ? 'Close Form' : 'Upload Medical Report'}
          </button>
        </div>

        {showUpload && (
          <form onSubmit={handleUpload} className="hv-form-grid" style={{ padding: 14, background: '#f8fafc', borderRadius: 12, marginBottom: 16 }}>
            <label>Report Name<input value={reportName} onChange={(e) => setReportName(e.target.value)} placeholder="e.g. January Lipid Panel" /></label>
            <label>Category<select value={category} onChange={(e) => setCategory(e.target.value)}>{categories.map((c) => <option key={c} value={c}>{c}</option>)}</select></label>
            <label>Report Date<input type="date" value={reportDate} onChange={(e) => setReportDate(e.target.value)} /></label>
            <label>Hospital / Lab Name<input value={hospitalName} onChange={(e) => setHospitalName(e.target.value)} placeholder="Apollo Diagnostics" /></label>
            <label className="hv-col-span-2">File (PDF, JPG, JPEG, PNG)<input type="file" required accept=".pdf,.jpg,.jpeg,.png" onChange={(e) => setFile(e.target.files?.[0] || null)} /></label>
            <label className="hv-col-span-2">Description (optional)<input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Fasting blood work..." /></label>
            <div className="hv-col-span-2">
              <button type="submit" className="hv-btn hv-btn-primary" disabled={!file}>Upload &amp; Process Report</button>
            </div>
          </form>
        )}

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 14 }}>
          {['All Records', ...categories].map((cat) => (
            <button
              key={cat}
              type="button"
              className={`hv-btn hv-btn-xs ${selectedCat === cat ? 'hv-btn-primary' : 'hv-btn-secondary'}`}
              onClick={() => setSelectedCat(cat)}
            >
              {cat}
            </button>
          ))}
        </div>

        {loading ? (
          <LoadingSection label="Loading your medical documents..." />
        ) : records.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead><tr><th>Document</th><th>Category</th><th>Uploaded By</th><th>AI Status</th><th>Doctor Review</th><th>Actions</th></tr></thead>
              <tbody>
                {records.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <strong>{r.name}</strong>
                      <small className="hv-cell-sub">{(r.report_date || r.uploaded_at).slice(0, 10)} {r.hospital_name ? `· ${r.hospital_name}` : ''}</small>
                    </td>
                    <td>{r.category}</td>
                    <td><StatusBadge status={r.uploaded_by_role === 'doctor' ? 'doctor' : 'patient'} /></td>
                    <td><StatusBadge status={r.ai_status} /></td>
                    <td><StatusBadge status={r.doctor_review_status} /></td>
                    <td>
                      <div style={{ display: 'flex', gap: 6 }}>
                        <button type="button" className="hv-btn hv-btn-secondary hv-btn-xs" onClick={() => void openViewer(r)}><Eye size={13} /> View</button>
                        {r.uploaded_by_role !== 'doctor' && r.doctor_review_status !== 'REVIEWED' && (
                          <button type="button" className="hv-btn hv-btn-ghost hv-btn-xs" onClick={async () => {
                            await call(`/patient/records/${encodeURIComponent(r.id)}`, { method: 'DELETE' });
                            await load();
                          }}><Trash2 size={13} /></button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="No medical records in this category" description="Upload a lab report or scan, or check All Records for doctor-shared documents." />
        )}
      </article>

      {viewerRec && (
        <div className="hv-modal-backdrop" role="dialog" aria-modal="true">
          <div className="hv-modal" style={{ maxWidth: 920, width: '95vw' }}>
            <div className="hv-modal-head">
              <div>
                <h3><FileText size={16} /> {viewerRec.name}</h3>
                <small className="hv-muted">{viewerRec.category} &bull; Uploaded by {viewerRec.uploaded_by_role} &bull; AI: {viewerRec.ai_status} &bull; Review: {viewerRec.doctor_review_status}</small>
              </div>
              <div style={{ display: 'flex', gap: 6 }}>
                <button type="button" className="hv-btn hv-btn-secondary hv-btn-xs" onClick={() => setZoom((z) => Math.max(0.6, z - 0.2))}><ZoomOut size={13} /></button>
                <button type="button" className="hv-btn hv-btn-secondary hv-btn-xs" onClick={() => setZoom((z) => Math.min(2, z + 0.2))}><ZoomIn size={13} /></button>
                {viewerUrl && <a href={viewerUrl} download={viewerRec.name} className="hv-btn hv-btn-secondary hv-btn-xs"><Download size={13} /> Download</a>}
                <button type="button" className="hv-icon-btn" onClick={() => setViewerRec(null)}>✕</button>
              </div>
            </div>
            <div className="hv-two-col" style={{ marginTop: 12 }}>
              <div style={{ minHeight: 420, border: '1px solid #e2e8f0', borderRadius: 10, overflow: 'auto', background: '#f8fafc', padding: 8 }}>
                {!viewerUrl ? (
                  <LoadingSection label="Loading authenticated file stream..." />
                ) : (viewerRec.content_type || '').startsWith('image/') ? (
                  <img src={viewerUrl} alt={viewerRec.name} style={{ transform: `scale(${zoom})`, transformOrigin: 'top left', maxWidth: '100%' }} />
                ) : (
                  <iframe title={viewerRec.name} src={viewerUrl} style={{ width: '100%', height: 420 * zoom, border: 'none' }} />
                )}
              </div>
              <div className="hv-stack-sm" style={{ maxHeight: 440, overflowY: 'auto' }}>
                <h4>Extracted Measurements &amp; AI Summary</h4>
                {viewerSummary && (
                  <div style={{ padding: 12, background: '#f0fdfa', border: '1px solid #99f6e4', borderRadius: 10, fontSize: 13 }}>
                    <strong>AI Summary</strong>
                    <p style={{ marginTop: 4 }}>{String((viewerSummary as { summary_en?: string; summary?: string }).summary_en || (viewerSummary as { summary?: string }).summary || JSON.stringify(viewerSummary))}</p>
                  </div>
                )}
                {viewerRec.extracted_labs?.length ? (
                  <table className="hv-table">
                    <thead><tr><th>Test</th><th>Value</th><th>Verified</th></tr></thead>
                    <tbody>
                      {viewerRec.extracted_labs.map((l, i) => (
                        <tr key={i}>
                          <td>{l.test || l.name}</td>
                          <td>{l.value} {l.unit || ''}</td>
                          <td><StatusBadge status={l.verified ? 'verified' : 'pending'} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : <p className="hv-muted">No structured numeric labs extracted from this document.</p>}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function PatientMedicalHistoryView({ call }: { call: PatientCall }) {
  const [data, setData] = useState<{
    personal: { patient_conditions: string[]; allergies: string[]; surgeries: string[]; hospitalisations: string[]; family_history: string[]; lifestyle_notes: string };
    doctor_confirmed_conditions: Array<{ DESCRIPTION: string; START?: string }>;
    timeline: Array<{ date: string; type: string; title: string; source: string }>;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [allergiesText, setAllergiesText] = useState('');
  const [conditionsText, setConditionsText] = useState('');
  const [surgeriesText, setSurgeriesText] = useState('');
  const [familyText, setFamilyText] = useState('');
  const [savedMsg, setSavedMsg] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    const res = await call<typeof data>('/patient/medical-history');
    if (res) {
      setData(res);
      setAllergiesText((res.personal.allergies || []).join(', '));
      setConditionsText((res.personal.patient_conditions || []).join(', '));
      setSurgeriesText((res.personal.surgeries || []).join(', '));
      setFamilyText((res.personal.family_history || []).join(', '));
    }
    setLoading(false);
  }, [call]);

  useEffect(() => {
    void load();
  }, [load]);

  async function savePersonal(ev: FormEvent) {
    ev.preventDefault();
    const split = (s: string) => s.split(',').map((x) => x.trim()).filter(Boolean);
    const res = await call('/patient/medical-history', {
      method: 'PATCH',
      body: {
        allergies: split(allergiesText),
        patient_conditions: split(conditionsText),
        surgeries: split(surgeriesText),
        family_history: split(familyText),
      },
    });
    if (res) {
      setSavedMsg('Personal medical history updated (doctor-confirmed diagnoses remain protected).');
      await load();
    }
  }

  if (loading && !data) return <LoadingSection label="Loading complete medical history & timeline..." />;

  return (
    <div className="hv-stack-md">
      {savedMsg && <div className="hv-banner-ok">{savedMsg}</div>}
      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head"><div><h3>Personal Medical History</h3><p>Patient-provided conditions, allergies, surgeries &amp; family history</p></div></div>
          <form onSubmit={savePersonal} className="hv-form-grid">
            <label className="hv-col-span-2">Known Allergies (comma-separated)<input value={allergiesText} onChange={(e) => setAllergiesText(e.target.value)} placeholder="Penicillin, Peanuts" /></label>
            <label className="hv-col-span-2">Self-Reported Conditions<input value={conditionsText} onChange={(e) => setConditionsText(e.target.value)} placeholder="Asthma, Seasonal allergy" /></label>
            <label className="hv-col-span-2">Previous Surgeries<input value={surgeriesText} onChange={(e) => setSurgeriesText(e.target.value)} placeholder="Appendectomy (2019)" /></label>
            <label className="hv-col-span-2">Family History<input value={familyText} onChange={(e) => setFamilyText(e.target.value)} placeholder="Type 2 Diabetes (father)" /></label>
            <div className="hv-col-span-2"><button type="submit" className="hv-btn hv-btn-primary">Save Personal History</button></div>
          </form>
          <div style={{ marginTop: 16 }}>
            <strong style={{ fontSize: 13 }}>Doctor-Confirmed Clinical Conditions (Read-Only):</strong>
            {data?.doctor_confirmed_conditions.length ? (
              <ul style={{ marginTop: 6 }}>{data.doctor_confirmed_conditions.map((c, i) => <li key={i}>{c.DESCRIPTION} ({String(c.START || '').slice(0, 10)})</li>)}</ul>
            ) : <p className="hv-muted" style={{ marginTop: 4 }}>No doctor-confirmed conditions recorded yet.</p>}
          </div>
        </article>

        <article className="hv-card">
          <div className="hv-card-head"><div><h3>Chronological Medical Timeline</h3><p>Unified view of uploads, consultations, prescriptions &amp; follow-ups</p></div></div>
          {data?.timeline.length ? (
            <div className="hv-stack-sm">
              {data.timeline.map((ev, i) => (
                <div key={i} style={{ display: 'flex', gap: 12, padding: '8px 10px', borderLeft: '3px solid #0d9488', background: '#f8fafc', borderRadius: 6 }}>
                  <strong style={{ minWidth: 84, fontSize: 12.5 }}>{ev.date || '—'}</strong>
                  <div style={{ fontSize: 13 }}>
                    <div>{ev.title}</div>
                    <small className="hv-muted">{ev.type} &bull; source: {ev.source}</small>
                  </div>
                </div>
              ))}
            </div>
          ) : <EmptyState title="Timeline is empty" description="Reports, consultations, and prescriptions will appear here chronologically." />}
        </article>
      </div>
    </div>
  );
}

export function PatientPrescriptionsView({ call }: { call: PatientCall }) {
  const [tab, setTab] = useState<'all' | 'active'>('all');
  const [items, setItems] = useState<PatientPrescription[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    const res = await call<PatientPrescription[]>(tab === 'active' ? '/patient/prescriptions/active' : '/patient/prescriptions');
    if (res) setItems(res);
    setLoading(false);
  }, [call, tab]);

  useEffect(() => { void load(); }, [load]);

  async function downloadPdf(rxId: string) {
    const token = await firebaseAuth?.currentUser?.getIdToken();
    const resp = await fetch(`${API_BASE}/patient/prescriptions/${encodeURIComponent(rxId)}/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) return;
    const url = URL.createObjectURL(await resp.blob());
    window.open(url, '_blank', 'noopener,noreferrer');
  }

  return (
    <article className="hv-card">
      <div className="hv-card-head">
        <div><h3><Pill size={16} className="hv-inline-icon" /> Prescriptions</h3><p>Verified prescriptions created by your doctors (read-only clinical copy)</p></div>
        <div style={{ display: 'flex', gap: 6 }}>
          <button type="button" className={`hv-btn hv-btn-xs ${tab === 'all' ? 'hv-btn-primary' : 'hv-btn-secondary'}`} onClick={() => setTab('all')}>All</button>
          <button type="button" className={`hv-btn hv-btn-xs ${tab === 'active' ? 'hv-btn-primary' : 'hv-btn-secondary'}`} onClick={() => setTab('active')}>Active</button>
        </div>
      </div>
      {loading ? <LoadingSection label="Loading prescriptions..." /> : items.length ? (
        <div className="hv-stack-sm">
          {items.map((rx) => (
            <div key={rx.id} style={{ padding: 14, border: '1px solid #e2e8f0', borderRadius: 12 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                <div>
                  <strong>{rx.doctor_name}</strong> <span className="hv-muted">{rx.doctor_qualification}</span>
                  <small className="hv-cell-sub">Date: {(rx.finalised_at || rx.created_at).slice(0, 10)}</small>
                </div>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                  <StatusBadge status={rx.status} />
                  <button type="button" className="hv-btn hv-btn-secondary hv-btn-xs" onClick={() => void downloadPdf(rx.id)}><Download size={13} /> PDF</button>
                </div>
              </div>
              <table className="hv-table">
                <thead><tr><th>Medicine</th><th>Dosage</th><th>Frequency</th><th>Duration</th><th>Instructions</th></tr></thead>
                <tbody>
                  {rx.medicines.map((m, i) => (
                    <tr key={i}><td><strong>{m.name}</strong></td><td>{m.dosage}</td><td>{m.frequency}</td><td>{m.duration}</td><td>{m.instructions || '—'}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      ) : <EmptyState title="No prescriptions yet" description="Doctor-finalised prescriptions will appear here automatically." />}
    </article>
  );
}

export function PatientConsultationsView({ call }: { call: PatientCall }) {
  const [items, setItems] = useState<PatientConsultation[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void (async () => {
      setLoading(true);
      const res = await call<PatientConsultation[]>('/patient/consultations');
      if (res) setItems(res);
      setLoading(false);
    })();
  }, [call]);

  return (
    <article className="hv-card">
      <div className="hv-card-head">
        <div><h3><Stethoscope size={16} className="hv-inline-icon" /> Consultation History</h3><p>Shared doctor diagnoses, treatment plans &amp; follow-up advice</p></div>
      </div>
      {loading ? <LoadingSection label="Loading consultations..." /> : items.length ? (
        <div className="hv-stack-sm">
          {items.map((c) => (
            <div key={c.id} style={{ padding: 14, border: '1px solid #e2e8f0', borderRadius: 12, background: '#ffffff' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                <strong>{c.doctor_name}</strong>
                <span className="hv-muted">{(c.finalised_at || c.created_at).slice(0, 10)}</span>
              </div>
              <p style={{ fontSize: 13 }}><strong>Chief Complaint:</strong> {c.chief_complaint || '—'}</p>
              <p style={{ fontSize: 13 }}><strong>Diagnosis:</strong> {c.diagnosis || '—'}</p>
              <p style={{ fontSize: 13 }}><strong>Treatment Plan:</strong> {c.treatment_plan || '—'}</p>
              {c.notes && <p style={{ fontSize: 13 }}><strong>Doctor Notes:</strong> {c.notes}</p>}
              {c.follow_up_notes && <p style={{ fontSize: 13 }}><strong>Follow-up:</strong> {c.follow_up_notes}</p>}
            </div>
          ))}
        </div>
      ) : <EmptyState title="No consultations recorded yet" description="Completed doctor consultations released to your account will appear here." />}
    </article>
  );
}
