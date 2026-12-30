import { useEffect, useState } from 'react';
import type { ConsentRecord } from '../../types';
import type { RequestOptions } from '../../api/client';

export default function PrivacyPanel({ pid, busy, call }: {
  pid: string; busy: boolean; call: <T>(path: string, opts?: RequestOptions) => Promise<T | null>; onResult: (value: unknown) => void;
}) {
  const [consents, setConsents] = useState<ConsentRecord[]>([]);
  const [doctors, setDoctors] = useState<Array<{ email: string; full_name: string }>>([]);
  const [email, setEmail] = useState('');
  const [scopes, setScopes] = useState(['passport_and_twin_read']);
  const [message, setMessage] = useState('');
  const [confirmDelete, setConfirmDelete] = useState(false);

  async function refresh() {
    const data = await call<ConsentRecord[]>('/consents/' + encodeURIComponent(pid));
    if (data) setConsents(data);
  }

  useEffect(() => {
    if (!pid) return;
    void refresh();
    void call<Array<{ email: string; full_name: string }>>('/care/consent-doctors').then((data) => { if (data) setDoctors(data); });
  }, [pid, call]);

  return <section>
    <h2>Share your health record</h2>
    <p className="muted">Grant access to a doctor assigned to your visit. Permission expires after 30 days and can be revoked any time.</p>
    <form onSubmit={async (event) => {
      event.preventDefault();
      for (const scope of scopes) {
        const granted = await call('/consents', { method: 'POST', body: { patient_id: pid, grantee_email: email, scope } });
        if (!granted) return;
      }
      setMessage('Permission granted.');
      setEmail('');
      await refresh();
    }}>
      <label>Doctor<select required value={email} onChange={(event) => setEmail(event.target.value)}>
        <option value="">Choose a doctor from your visits</option>
        {doctors.map((doctor) => <option key={doctor.email} value={doctor.email}>{doctor.full_name || doctor.email}</option>)}
      </select></label>
      {!doctors.length && <p className="muted">Your doctor appears here after you book a visit.</p>}
      {[['passport_and_twin_read', 'View passport and HealthTwin'], ['passport_read_and_verify', 'Review and verify uploaded measurements']].map(([scope, label]) =>
        <label className="check-line" key={scope}><input type="checkbox" checked={scopes.includes(scope)} onChange={(event) => setScopes((current) => event.target.checked ? [...current, scope] : current.filter((item) => item !== scope))} />{label}</label>)}
      <button disabled={!pid || busy || !email || !scopes.length}>Grant access</button>
    </form>
    {message && <p role="status" className="success-note">{message}</p>}
    <h3>Sharing permissions</h3>
    {!consents.length && <p className="muted">No permissions to show.</p>}
    {consents.map((consent) => <div key={consent.id} className="queue-row">
      <span>{consent.grantee_email} · {consent.scope === 'passport_read_and_verify' ? 'Verify reports' : 'Read records'} · {consent.active ? (consent.expires_at && Date.parse(consent.expires_at) <= Date.now() ? 'Expired' : 'Active') : 'Revoked'}</span>
      {consent.active && <button className="subtle" disabled={busy} onClick={async () => { await call('/consents/' + consent.id, { method: 'DELETE' }); await refresh(); }}>Revoke</button>}
    </div>)}
    <hr /><h3>Manage your data</h3>
    {confirmDelete ? <><p>Delete your uploaded reports, self-entered readings, snapshots and sharing permissions?</p><button disabled={busy} onClick={async () => {
      const deleted = await call('/patients/' + encodeURIComponent(pid) + '/user-data', { method: 'DELETE' });
      if (deleted) { setMessage('Your uploaded reports and self-entered data were deleted.'); setConsentEmpty(); }
    }}>Confirm deletion</button><button className="subtle" onClick={() => setConfirmDelete(false)}>Keep my data</button></>
      : <button className="subtle" disabled={!pid} onClick={() => setConfirmDelete(true)}>Delete user-added data</button>}
  </section>;

  function setConsentEmpty() {
    setConsents([]);
    setConfirmDelete(false);
  }
}
