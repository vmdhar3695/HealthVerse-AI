import { useEffect, useState, type FormEvent } from 'react';
import { CalendarDays, Radio, Building2 } from 'lucide-react';
import { API_BASE, type RequestOptions } from '../../api/client';
import { firebaseAuth } from '../../api/firebase';
import type { Workspace } from '../../hooks/useHealthVerse';
import PartnerWizard, { type Partner } from '../administration/PartnerWizard';

type Call = <T>(path: string, options?: RequestOptions) => Promise<T | null>;
type Application = Partner & { status: string; registration_number: string; services: string; applicant_email: string };
type Doctor = { id: string; full_name: string; email: string };
type Visit = { id: string; hospital_id: string; doctor_name: string; department: string; scheduled_at: string; status: string; checked_in_at?: string; service_started_at?: string; reference?: string };

const actions: Record<string, [string, string][]> = {
  patient: [['booked', 'cancelled']],
  admin: [['booked', 'checked_in'], ['booked', 'no_show'], ['booked', 'cancelled']],
  doctor: [['checked_in', 'in_consultation'], ['in_consultation', 'completed']],
};
const actionText: Record<string, string> = { cancelled: 'Cancel visit', checked_in: 'Check in', in_consultation: 'Start consultation', completed: 'Complete visit', no_show: 'Mark no-show' };

function formatDate(value: string) {
  return new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}

export default function CareWorkspace({ auth, call, view = 'all' }: { auth: Workspace; call: Call; view?: 'all' | 'hospitals' | 'approvals' | 'staff' | 'queue' }) {
  const [applications, setApplications] = useState<Application[]>([]);
  const [partners, setPartners] = useState<Partner[]>([]);
  const [hospital, setHospital] = useState(new URLSearchParams(location.search).get('hospital') || '');
  const [slots, setSlots] = useState<Visit[]>([]);
  const [visits, setVisits] = useState<Visit[]>([]);
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [connected, setConnected] = useState(false);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [message, setMessage] = useState('');
  const [partnerFilter, setPartnerFilter] = useState('');
  const [saving, setSaving] = useState(false);
  const isStaffPage = auth.role === 'super_admin';

  async function refreshVisits() {
    const rows = await call<Visit[]>('/care/visits');
    if (rows) setVisits(rows);
  }

  useEffect(() => {
    void call<Partner[]>('/care/partners').then((rows) => { if (rows) setPartners(rows); });
    if (auth.role === 'super_admin') void call<Application[]>('/care/applications').then((rows) => { if (rows) setApplications(rows); });
    if (auth.role === 'admin') void call<Doctor[]>('/care/doctors').then((rows) => { if (rows) setDoctors(rows); });
  }, [auth.role, call]);

  useEffect(() => {
    if (auth.role !== 'patient' || !hospital) return;
    let active = true;
    void call<Visit[]>('/care/slots/' + encodeURIComponent(hospital)).then((rows) => {
      if (active && rows) setSlots(rows);
    });
    return () => { active = false; };
  }, [auth.role, hospital, call]);

  useEffect(() => {
    if (isStaffPage) return;
    let socket: WebSocket | undefined;
    let closed = false;
    let reconnect: ReturnType<typeof setTimeout>;
    let refresh: ReturnType<typeof setInterval>;
    async function connect() {
      const token = await firebaseAuth?.currentUser?.getIdToken().catch(() => undefined);
      if (closed || !token) return;
      const url = new URL(API_BASE + '/care/live', location.origin);
      url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
      socket = new WebSocket(url);
      socket.onopen = () => socket?.send(token);
      socket.onmessage = (event) => {
        if (closed) return;
        try { setVisits(JSON.parse(event.data) as Visit[]); setConnected(true); } catch { setConnected(false); }
      };
      socket.onclose = () => {
        if (closed) return;
        setConnected(false);
        clearInterval(refresh);
        reconnect = setTimeout(() => { void refreshVisits(); void connect(); }, 8000);
      };
      refresh = setInterval(async () => {
        const current = await firebaseAuth?.currentUser?.getIdToken().catch(() => undefined);
        if (!closed && current && socket?.readyState === WebSocket.OPEN) socket.send(current);
      }, 30000);
    }
    void refreshVisits();
    void connect();
    return () => { closed = true; clearTimeout(reconnect); clearInterval(refresh); socket?.close(); };
  }, [isStaffPage, call]);

  async function submit(event: FormEvent<HTMLFormElement>, kind: 'invite' | 'slot') {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form));
    let path = '/care/staff';
    let body: object = values;
    if (kind === 'slot') {
      path = '/care/slots';
      body = { ...values, doctor_id: auth.role === 'doctor' ? auth.sub : values.doctor_id, scheduled_at: new Date(String(values.scheduled_at)).toISOString() };
    }
    setSaving(true);
    const result = await call<Partner>(path, { method: 'POST', body });
    setSaving(false);
    if (!result) return;
    form.reset();
    setMessage(kind === 'invite' ? 'Staff access approved. The invitee can sign in with their verified email.' : 'Appointment slot published.');
  }

  function matchesPartner(item: Partner) {
    return (item.name + ' ' + item.city).toLowerCase().includes(partnerFilter.trim().toLowerCase());
  }

  const visibleVisits = view === 'queue' ? visits.filter((item) => ['checked_in', 'in_consultation'].includes(item.status)) : visits;

  return <>
    {message && <p role="status" className="success-note">{message}</p>}
    {isStaffPage ? <>
      {(view === "all" || view === "approvals") && <section><h2>Hospital applications</h2>
        {!applications.length && <p className="muted">No applications to review.</p>}
        {applications.map((application) => <article className="visit-row" key={application.id}>
          <div><strong>{application.name} ? {application.city}</strong><p>{application.registration_number} ? {application.services}</p>
          <p>{application.applicant_email}</p><span className="visit-status">{application.status.replaceAll('_', ' ')}</span></div>
          {application.status === 'submitted' && <div className="action-group">{[['approved', 'Approve'], ['correction_requested', 'Request corrections'], ['rejected', 'Reject']].map(([status, label]) =>
            <button key={status} disabled={saving} onClick={async () => {
              setSaving(true);
              const changed = await call('/care/applications/' + application.id, { method: 'PATCH', body: { status } });
              if (changed) {
                setApplications((rows) => rows.map((item) => item.id === application.id ? { ...item, status } : item));
                const updatedPartners = await call<Partner[]>('/care/partners');
                if (updatedPartners) setPartners(updatedPartners);
              }
              setSaving(false);
            }}>{label}</button>)}</div>}
        </article>)}
      </section>}
      {view === "hospitals" && <section><h2>Partner hospitals</h2>
        <label>Search hospitals<input value={partnerFilter} onChange={(event) => setPartnerFilter(event.target.value)} placeholder="Hospital name or city" /></label>
        {!partners.some(matchesPartner) && <p className="muted">No matching partner hospitals.</p>}
        <div className="admin-directory">{partners.filter(matchesPartner).map((item) => <article key={item.id}><Building2 size={21} /><strong>{item.name}</strong><small>{item.city}{item.address ? ' ? ' + item.address : ''}</small>{Boolean(item.departments?.length) && <small>{item.departments?.join(', ')}</small>}<span className="visit-status">Active partner</span></article>)}</div>
      </section>}
      {(view === "all" || view === "hospitals") && <PartnerWizard call={call} onAdded={(hospital) => setPartners((rows) => [...rows, hospital])} />}
      {(view === "all" || view === "staff") && <section><h2>Approve staff access</h2>
        <form className="care-form" onSubmit={(e) => void submit(e, 'invite')}>
          <label>Staff email<input type="email" name="email" required /></label>
          <label>Workspace<select name="role"><option value="doctor">Doctor</option><option value="admin">Hospital administrator</option></select></label>
          <label>Partner hospital<select name="hospital_id" required defaultValue=""><option value="" disabled>Choose a hospital</option>{partners.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <button disabled={saving || !partners.length}>Approve access</button>
        </form>
      </section>}
    </> : <>
      {view !== 'queue' && (auth.role === 'patient' ? <section>
        <h2><CalendarDays size={23} /> Book a visit</h2>
        <label>Partner hospital<select value={hospital} onChange={(e) => { setSlots([]); setHospital(e.target.value); }}><option value="">Choose a hospital</option>{partners.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.city}</option>)}</select></label>
        {!partners.length && <p className="muted">No partner hospitals are listed yet.</p>}
        {hospital && !slots.length && <p className="muted">No appointments are currently available for this hospital.</p>}
        {slots.map((slot) => <article className="visit-row" key={slot.id}><div><strong>{slot.doctor_name}</strong><p>{slot.department} · {formatDate(slot.scheduled_at)}</p></div>
          <button disabled={saving} onClick={async () => {
            setSaving(true);
            const booked = await call<Visit>('/care/slots/' + encodeURIComponent(slot.id) + '/book', { method: 'POST' });
            if (booked) { setSlots((rows) => rows.filter((row) => row.id !== slot.id)); setMessage('Your appointment is booked.'); await refreshVisits(); }
            setSaving(false);
          }}>Book visit</button></article>)}
      </section> : <section>
        <h2><CalendarDays size={23} /> Publish an appointment slot</h2>
        <form className="care-form" onSubmit={(e) => void submit(e, 'slot')}>
          {auth.role === 'admin' && <label>Doctor<select name="doctor_id" required defaultValue=""><option value="" disabled>Select a doctor</option>{doctors.map((doctor) => <option value={doctor.id} key={doctor.id}>{doctor.full_name || doctor.email}</option>)}</select></label>}
          <label>Department<input name="department" required minLength={2} maxLength={100} /></label>
          <label>Local date and time<input type="datetime-local" name="scheduled_at" required /></label>
          <button disabled={saving || (auth.role === 'admin' && !doctors.length)}>Publish slot</button>
        </form>
        {auth.role === 'admin' && !doctors.length && <p className="muted">An approved doctor must sign in before you can publish their slots.</p>}
      </section>)}
      <section>
        <div className="section-heading"><h2>{view === 'queue' ? 'Live queue' : auth.role === 'patient' ? 'My visits' : 'Appointment board'}</h2><span className="live-label"><Radio size={16} /> {connected ? 'Live updates' : 'Refresh available'}</span></div>
        {!visibleVisits.length && <p className="muted">{view === "queue" ? "No checked-in visits right now." : "No visits to show yet."}</p>}
        {visibleVisits.map((visit) => <article className="visit-row" key={visit.id}><div>
          <strong>{visit.doctor_name} · {visit.department}</strong>
          <p>{formatDate(visit.scheduled_at)} · {partners.find((item) => item.id === visit.hospital_id)?.name}</p>
          {visit.reference && <p>Booking reference <strong>{visit.reference}</strong></p>}
          <small className="visit-status">{visit.status.replaceAll('_', ' ')}</small>
          {visit.checked_in_at && visit.service_started_at && <p>Wait after check-in: {Math.round((Date.parse(visit.service_started_at) - Date.parse(visit.checked_in_at)) / 60000)} min</p>}
        {auth.role === 'doctor' && visit.status === 'in_consultation' && <label>Consultation note<textarea maxLength={4000} value={notes[visit.id] || ''} onChange={(event) => setNotes((current) => ({ ...current, [visit.id]: event.target.value }))} /></label>}
        </div><div className="action-group">{actions[auth.role]?.filter(([from]) => from === visit.status).map(([, to]) =>
          <button key={to} disabled={saving} onClick={async () => {
            setSaving(true);
            const changed = await call<Visit>('/care/visits/' + encodeURIComponent(visit.id), { method: 'PATCH', body: { status: to, consultation_note: to === "completed" ? notes[visit.id] || "" : "" } });
            if (changed) setVisits((rows) => rows.map((row) => row.id === changed.id ? changed : row));
            setSaving(false);
          }}>{actionText[to]}</button>)}</div></article>)}
        <button className="subtle" onClick={() => void refreshVisits()}>Refresh visits</button>
        {auth.role === 'patient' && visits.length > 0 && <a className="btn-outline" href="/workspace?panel=privacy">Manage doctor access</a>}
      </section>
    </>}
  </>;
}
