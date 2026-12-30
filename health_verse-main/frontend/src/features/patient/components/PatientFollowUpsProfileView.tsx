import { Bell, CalendarClock, CheckCheck, Shield, Trash2, User } from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { EmptyState, LoadingSection, StatusBadge } from '../../administration/components/AdminUI';
import type { PatientCall, PatientProfileData } from '../types';

export function PatientFollowUpsView({ call }: { call: PatientCall }) {
  const [items, setItems] = useState<Array<{ id: string; doctor_name: string; recommended_date: string; instructions?: string; status: string }>>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void (async () => {
      setLoading(true);
      const res = await call<typeof items>('/patient/follow-ups');
      if (res) setItems(res);
      setLoading(false);
    })();
  }, [call]);

  return (
    <article className="hv-card">
      <div className="hv-card-head"><div><h3><CalendarClock size={16} className="hv-inline-icon" /> Doctor Follow-ups</h3><p>Follow-up plans recommended after your consultations</p></div></div>
      {loading ? <LoadingSection label="Loading follow-ups..." /> : items.length ? (
        <div className="hv-table-wrap">
          <table className="hv-table">
            <thead><tr><th>Doctor</th><th>Recommended Date</th><th>Instructions</th><th>Status</th></tr></thead>
            <tbody>
              {items.map((f) => (
                <tr key={f.id}>
                  <td><strong>{f.doctor_name}</strong></td>
                  <td>{String(f.recommended_date).slice(0, 10)}</td>
                  <td>{f.instructions || 'General clinical follow-up'}</td>
                  <td><StatusBadge status={f.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <EmptyState title="No follow-ups scheduled" description="Doctor-recommended follow-up reminders appear here." />}
    </article>
  );
}

export function PatientNotificationsView({ call, onRefreshBadge }: { call: PatientCall; onRefreshBadge: () => void }) {
  const [data, setData] = useState<{ notifications: Array<{ id: string; category?: string; title: string; message?: string; read: boolean; created_at: string }>; unread_count: number } | null>(null);
  const [filter, setFilter] = useState('all');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    const res = await call<typeof data>('/patient/notifications');
    if (res) setData(res);
    setLoading(false);
  }, [call]);

  useEffect(() => { void load(); }, [load]);

  const list = (data?.notifications || []).filter((n) => filter === 'all' || (n.category || '').toLowerCase().includes(filter));

  return (
    <article className="hv-card">
      <div className="hv-card-head">
        <div><h3><Bell size={16} className="hv-inline-icon" /> Notifications</h3><p>Appointments, doctor-uploaded reports, prescriptions &amp; HealthTwin alerts</p></div>
        <button type="button" className="hv-btn hv-btn-secondary hv-btn-sm" onClick={async () => {
          await call('/patient/notifications/read-all', { method: 'PATCH' });
          await load();
          onRefreshBadge();
        }}><CheckCheck size={14} /> Mark All Read</button>
      </div>
      <div style={{ display: 'flex', gap: 6, marginBottom: 14, flexWrap: 'wrap' }}>
        {['all', 'appointment', 'report', 'prescription', 'health'].map((c) => (
          <button key={c} type="button" className={`hv-btn hv-btn-xs ${filter === c ? 'hv-btn-primary' : 'hv-btn-secondary'}`} onClick={() => setFilter(c)}>
            {c.toUpperCase()}
          </button>
        ))}
      </div>
      {loading ? <LoadingSection label="Loading notifications..." /> : list.length ? (
        <div className="hv-stack-sm">
          {list.map((n) => (
            <div key={n.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: 12, borderRadius: 10, border: '1px solid #e2e8f0', background: n.read ? '#ffffff' : '#f0fdfa' }}>
              <div>
                <strong>{n.title}</strong>
                {n.message && <p style={{ fontSize: 13, margin: '3px 0' }}>{n.message}</p>}
                <small className="hv-muted">{n.created_at.slice(0, 16).replace('T', ' ')}</small>
              </div>
              {!n.read && (
                <button type="button" className="hv-btn hv-btn-ghost hv-btn-xs" onClick={async () => {
                  await call(`/patient/notifications/${encodeURIComponent(n.id)}/read`, { method: 'PATCH' });
                  await load();
                  onRefreshBadge();
                }}>Mark read</button>
              )}
            </div>
          ))}
        </div>
      ) : <EmptyState title="No notifications" description="You are all caught up." />}
    </article>
  );
}

export function PatientProfileAndPrivacyView({ call }: { call: PatientCall }) {
  const [profile, setProfile] = useState<PatientProfileData | null>(null);
  const [privacy, setPrivacy] = useState<{ consents: Array<{ id: string; grantee_id: string; purpose: string; scopes: string[]; expires_at: string }>; doctors: Array<{ id: string; user_id?: string; full_name: string; specialization: string }> } | null>(null);
  const [grantee, setGrantee] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    const [p, pr] = await Promise.all([
      call<PatientProfileData>('/patient/profile'),
      call<typeof privacy>('/patient/privacy/permissions'),
    ]);
    if (p) setProfile(p);
    if (pr) {
      setPrivacy(pr);
      const firstDoc = pr.doctors.find((d) => d.user_id || d.id);
      if (firstDoc && !grantee) setGrantee(firstDoc.user_id || firstDoc.id);
    }
    setLoading(false);
  }, [call, grantee]);

  useEffect(() => { void load(); }, [load]);

  async function saveProfile(ev: FormEvent) {
    ev.preventDefault();
    if (!profile) return;
    const res = await call<PatientProfileData>('/patient/profile', {
      method: 'PATCH',
      body: {
        full_name: profile.full_name,
        phone: profile.phone,
        date_of_birth: profile.date_of_birth,
        gender: profile.gender,
        address: profile.address,
        blood_group: profile.blood_group,
      },
    });
    if (res) {
      setProfile(res);
      setNotice('Personal profile saved.');
    }
  }

  async function saveEmergency(ev: FormEvent) {
    ev.preventDefault();
    if (!profile) return;
    await call('/patient/emergency-contact', { method: 'PATCH', body: profile.emergency_contact });
    setNotice('Emergency contact updated.');
  }

  async function grantDoctor(ev: FormEvent) {
    ev.preventDefault();
    if (!grantee) return;
    const res = await call('/patient/privacy/grants', {
      method: 'POST',
      body: { grantee_id: grantee, purpose: 'clinical_care', expires_hours: 720 },
    });
    if (res) {
      setNotice('Doctor access consent granted.');
      await load();
    }
  }

  if (loading && !profile) return <LoadingSection label="Loading profile and privacy permissions..." />;
  if (!profile) return null;

  return (
    <div className="hv-stack-md">
      {notice && <div className="hv-banner-ok">{notice}</div>}
      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head"><div><h3><User size={16} className="hv-inline-icon" /> Personal Information</h3><p>Patient ID: {profile.patient_code}</p></div></div>
          <form onSubmit={saveProfile} className="hv-form-grid">
            <label>Full Name<input value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} /></label>
            <label>Email<input value={profile.email} disabled /></label>
            <label>Phone<input value={profile.phone} onChange={(e) => setProfile({ ...profile, phone: e.target.value })} /></label>
            <label>Date of Birth<input type="date" value={profile.date_of_birth} onChange={(e) => setProfile({ ...profile, date_of_birth: e.target.value })} /></label>
            <label>Gender<select value={profile.gender} onChange={(e) => setProfile({ ...profile, gender: e.target.value })}><option value="">Select</option><option value="F">Female</option><option value="M">Male</option><option value="other">Other</option></select></label>
            <label>Blood Group<input value={profile.blood_group} onChange={(e) => setProfile({ ...profile, blood_group: e.target.value })} placeholder="O+, B+, AB-..." /></label>
            <label className="hv-col-span-2">Address<input value={profile.address} onChange={(e) => setProfile({ ...profile, address: e.target.value })} /></label>
            <div className="hv-col-span-2"><button type="submit" className="hv-btn hv-btn-primary">Update Profile</button></div>
          </form>
        </article>

        <div className="hv-stack-md">
          <article className="hv-card">
            <div className="hv-card-head"><div><h3>Emergency Contact</h3></div></div>
            <form onSubmit={saveEmergency} className="hv-form-grid">
              <label>Contact Name<input value={profile.emergency_contact.name} onChange={(e) => setProfile({ ...profile, emergency_contact: { ...profile.emergency_contact, name: e.target.value } })} /></label>
              <label>Relationship<input value={profile.emergency_contact.relationship} onChange={(e) => setProfile({ ...profile, emergency_contact: { ...profile.emergency_contact, relationship: e.target.value } })} /></label>
              <label className="hv-col-span-2">Phone<input value={profile.emergency_contact.phone} onChange={(e) => setProfile({ ...profile, emergency_contact: { ...profile.emergency_contact, phone: e.target.value } })} /></label>
              <div className="hv-col-span-2"><button type="submit" className="hv-btn hv-btn-secondary">Save Emergency Contact</button></div>
            </form>
          </article>

          <article className="hv-card">
            <div className="hv-card-head"><div><h3><Shield size={16} className="hv-inline-icon" /> Doctor Access &amp; Consent</h3><p>Control which doctors can inspect your reports &amp; HealthTwin</p></div></div>
            <form onSubmit={grantDoctor} style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
              <select style={{ flex: 1 }} value={grantee} onChange={(e) => setGrantee(e.target.value)}>
                {(privacy?.doctors || []).map((d) => (
                  <option key={d.id} value={d.user_id || d.id}>{d.full_name} ({d.specialization})</option>
                ))}
              </select>
              <button type="submit" className="hv-btn hv-btn-primary hv-btn-sm">Grant Access</button>
            </form>
            {privacy?.consents.length ? (
              <div className="hv-stack-sm">
                {privacy.consents.map((c) => (
                  <div key={c.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: 8, border: '1px solid #e2e8f0', borderRadius: 8 }}>
                    <div>
                      <strong style={{ fontSize: 13 }}>{c.grantee_id}</strong>
                      <small className="hv-cell-sub">{c.purpose} &bull; Expires: {c.expires_at.slice(0, 10)}</small>
                    </div>
                    <button type="button" className="hv-btn hv-btn-ghost hv-btn-xs" onClick={async () => {
                      await call(`/patient/privacy/grants/${encodeURIComponent(c.id)}`, { method: 'DELETE' });
                      await load();
                    }}><Trash2 size={13} /> Revoke</button>
                  </div>
                ))}
              </div>
            ) : <p className="hv-muted">No active doctor consents granted.</p>}
          </article>
        </div>
      </div>
    </div>
  );
}
