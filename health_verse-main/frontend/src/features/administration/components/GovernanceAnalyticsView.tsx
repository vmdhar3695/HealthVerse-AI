import { Bell, CheckCircle2, Download, KeyRound, Mail, RefreshCw, Save, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { API_BASE } from '../../../api/client';
import { firebaseAuth } from '../../../api/firebase';
import type { FacilityItem } from '../../../types';
import EvaluationPanel from '../../evaluation/EvaluationPanel';
import type { AdminCall } from '../types';
import { EmptyState, LoadingSection, StatusBadge } from './AdminUI';

export function GovernanceAnalyticsView({
  mode,
  call,
  isSuperAdmin,
  selectedHospitalId,
}: {
  mode: 'analytics' | 'notifications' | 'audits' | 'directory' | 'research' | 'settings';
  call: AdminCall;
  isSuperAdmin: boolean;
  selectedHospitalId: string;
}) {
  const [loading, setLoading] = useState(true);
  const [notifData, setNotifData] = useState<{
    smtp_configured: boolean;
    email_logs: { id: string; recipient_email: string; template_key: string; subject: string; status: string; created_at: string }[];
    templates: { key: string; subject: string; title: string }[];
  } | null>(null);
  const [audits, setAudits] = useState<
    { timestamp: string; actor_email: string; actor_role: string; action: string; target_type: string; target_id: string; status: string; details?: string }[]
  >([]);
  const [facilities, setFacilities] = useState<FacilityItem[]>([]);
  const [settings, setSettings] = useState<{
    timezone: string;
    slot_duration_min: number;
    allow_walkins: boolean;
    auto_queue_notifications: boolean;
    emergency_fast_track: boolean;
    maintenance_mode: boolean;
    clinical_disclaimer: string;
  } | null>(null);
  const [notice, setNotice] = useState('');

  // Quick email / OTP state
  const [emailTo, setEmailTo] = useState('');
  const [emailTitle, setEmailTitle] = useState('Hospital Operational Dispatch');
  const [emailMsg, setEmailMsg] = useState('');
  const [otpEmail, setOtpEmail] = useState('');

  const scopeParam = isSuperAdmin && selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';

  async function refresh() {
    setLoading(true);
    if (mode === 'notifications') {
      const res = await call<typeof notifData>(`/admin/notifications${scopeParam}`);
      if (res) setNotifData(res);
    } else if (mode === 'audits') {
      const res = await call<typeof audits>(`/admin/audits${scopeParam}`);
      if (res) setAudits(res);
    } else if (mode === 'directory' && isSuperAdmin) {
      const res = await call<FacilityItem[]>('/super-admin/facilities/manual-review?limit=25');
      if (res) setFacilities(res);
    } else if (mode === 'settings') {
      const res = await call<typeof settings>(`/admin/settings${scopeParam}`);
      if (res) setSettings(res);
    }
    setLoading(false);
  }

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, scopeParam]);

  async function downloadCsv(kind: string) {
    const token = await firebaseAuth?.currentUser?.getIdToken();
    const res = await fetch(`${API_BASE}/admin/analytics/export/${kind}${scopeParam}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `healthverse_${kind}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function sendDispatch(ev: React.FormEvent) {
    ev.preventDefault();
    const res = await call<{ status: string }>('/admin/notifications/send', {
      method: 'POST',
      body: {
        hospital_id: isSuperAdmin && selectedHospitalId ? selectedHospitalId : undefined,
        recipient_email: emailTo,
        template_key: 'custom',
        subject: emailTitle,
        title: emailTitle,
        message: emailMsg,
      },
    });
    if (res) {
      setNotice(`Email queued (${res.status}).`);
      setEmailTo('');
      setEmailMsg('');
      await refresh();
    }
  }

  async function sendOtpTest(ev: React.FormEvent) {
    ev.preventDefault();
    const res = await call<{ delivery_status: string }>('/admin/otp/issue', {
      method: 'POST',
      body: { email: otpEmail, purpose: 'verification', hospital_id: isSuperAdmin && selectedHospitalId ? selectedHospitalId : undefined },
    });
    if (res) {
      setNotice(`Hashed 6-digit OTP issued (${res.delivery_status}).`);
      await refresh();
    }
  }

  async function saveSettings(ev: React.FormEvent) {
    ev.preventDefault();
    if (!settings) return;
    const res = await call<typeof settings>('/admin/settings', {
      method: 'PATCH',
      body: { ...settings, hospital_id: isSuperAdmin && selectedHospitalId ? selectedHospitalId : undefined },
    });
    if (res) {
      setSettings(res);
      setNotice('Operational configuration saved.');
    }
  }

  if (mode === 'research') {
    return <EvaluationPanel busy={false} call={call} />;
  }

  if (loading && mode !== 'analytics') {
    return <LoadingSection label="Loading governance & platform telemetry..." />;
  }

  if (mode === 'directory') {
    return (
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>OSM Facility Directory Review Queue</h3>
            <p>Curate imported OpenStreetMap healthcare locations marked for manual classification.</p>
          </div>
        </div>
        {facilities.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead>
                <tr><th>Facility Name</th><th>City / District</th><th>Source Category</th><th>Classify</th></tr>
              </thead>
              <tbody>
                {facilities.map((f, idx) => (
                  <tr key={f.source_id || idx}>
                    <td><strong>{f.properties?.name || 'Unnamed Facility'}</strong></td>
                    <td>{f.properties?.source_state_ut || '—'}</td>
                    <td><StatusBadge status={f.properties?.cleaned_category} /></td>
                    <td>
                      <div className="hv-action-row">
                        {(['hospital', 'clinic', 'pharmacy'] as const).map((cat) => (
                          <button
                            key={cat}
                            type="button"
                            className="hv-btn hv-btn-xs hv-btn-secondary"
                            disabled={!f.source_id}
                            onClick={async () => {
                              if (!f.source_id) return;
                              await call(`/super-admin/facilities/${encodeURIComponent(f.source_id)}`, {
                                method: 'PATCH',
                                body: { cleaned_category: cat },
                              });
                              await refresh();
                            }}
                          >
                            {cat}
                          </button>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="OSM review queue clear" description="All flagged public directory entries have been reviewed." />
        )}
      </article>
    );
  }

  if (mode === 'analytics') {
    return (
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>Operational Reports &amp; CSV Exports</h3>
            <p>Download privacy-safe operational datasets without exposing private clinical histories.</p>
          </div>
        </div>
        <div className="hv-export-grid">
          {[
            { kind: 'appointments', title: 'Appointments Ledger', desc: 'Scheduled times, doctors, departments, check-in & completion statuses' },
            { kind: 'queue', title: 'Live Queue & Wait Times', desc: 'Tokens, triage acuity, ML wait estimates, and processing timestamps' },
            { kind: 'doctors', title: 'Verified Doctors Directory', desc: 'Specializations, licenses, departments, and verification status' },
            { kind: 'audits', title: 'RBAC & Audit Trail', desc: 'Administrative mutations, approvals, and blocked cross-tenant attempts' },
          ].map((item) => (
            <section key={item.kind} className="hv-export-card">
              <div>
                <h4>{item.title}</h4>
                <p>{item.desc}</p>
              </div>
              <button type="button" className="hv-btn hv-btn-primary" onClick={() => void downloadCsv(item.kind)}>
                <Download size={15} /> Download CSV
              </button>
            </section>
          ))}
        </div>
      </article>
    );
  }

  if (mode === 'notifications') {
    return (
      <div className="hv-stack-md">
        {notice && <div className="hv-banner-ok">{notice}</div>}
        <div className="hv-two-col">
          <article className="hv-card">
            <div className="hv-card-head">
              <div>
                <h3><Mail size={16} className="hv-inline-icon" /> Dispatch Operational Email</h3>
                <p>
                  Gmail SMTP: {notifData?.smtp_configured ? 'Connected via .env credentials' : 'Local audit-log mode (add EMAIL_APP_PASSWORD in .env for live SMTP)'}
                </p>
              </div>
              <StatusBadge status={notifData?.smtp_configured ? 'active' : 'logged_no_smtp'} />
            </div>
            <form onSubmit={sendDispatch} className="hv-form-grid">
              <label className="hv-col-span-2">
                Recipient Email *
                <input type="email" required value={emailTo} onChange={(e) => setEmailTo(e.target.value)} placeholder="recipient@example.com" />
              </label>
              <label className="hv-col-span-2">
                Subject *
                <input required value={emailTitle} onChange={(e) => setEmailTitle(e.target.value)} />
              </label>
              <label className="hv-col-span-2">
                Message *
                <textarea rows={3} required value={emailMsg} onChange={(e) => setEmailMsg(e.target.value)} placeholder="Operational notice or queue announcement..." />
              </label>
              <div className="hv-col-span-2">
                <button type="submit" className="hv-btn hv-btn-primary">Send Notification</button>
              </div>
            </form>
          </article>

          <article className="hv-card">
            <div className="hv-card-head">
              <div>
                <h3><KeyRound size={16} className="hv-inline-icon" /> Email OTP Verification Service</h3>
                <p>Issues SHA-256 salted 6-digit verification codes with 10-minute expiry.</p>
              </div>
            </div>
            <form onSubmit={sendOtpTest} className="hv-form-grid">
              <label className="hv-col-span-2">
                Staff or Hospital Email *
                <input type="email" required value={otpEmail} onChange={(e) => setOtpEmail(e.target.value)} placeholder="verify@hospital.org" />
              </label>
              <div className="hv-col-span-2">
                <button type="submit" className="hv-btn hv-btn-teal">Issue Verification OTP</button>
              </div>
            </form>
          </article>
        </div>

        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3><Bell size={16} className="hv-inline-icon" /> Email Delivery Log</h3>
              <p>Every hospital approval, doctor invitation, booking receipt, and OTP dispatch is audited.</p>
            </div>
          </div>
          {notifData?.email_logs?.length ? (
            <div className="hv-table-wrap">
              <table className="hv-table">
                <thead>
                  <tr><th>Recipient</th><th>Template</th><th>Subject</th><th>Status</th><th>Time</th><th>Retry</th></tr>
                </thead>
                <tbody>
                  {notifData.email_logs.map((log) => (
                    <tr key={log.id}>
                      <td>{log.recipient_email}</td>
                      <td><code>{log.template_key}</code></td>
                      <td>{log.subject}</td>
                      <td><StatusBadge status={log.status} /></td>
                      <td>{new Date(log.created_at).toLocaleString()}</td>
                      <td>
                        <button
                          type="button"
                          className="hv-icon-btn"
                          title="Retry dispatch"
                          onClick={async () => {
                            await call(`/admin/notifications/${log.id}/retry`, { method: 'POST' });
                            await refresh();
                          }}
                        >
                          <RefreshCw size={14} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No email dispatches yet" description="System emails from approvals, doctor invites, or dispatches appear here." />
          )}
        </article>
      </div>
    );
  }

  if (mode === 'audits') {
    return (
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3><ShieldCheck size={16} className="hv-inline-icon" /> Security &amp; Operations Audit Trail</h3>
            <p>Every administrative mutation, consent check, and denied cross-tenant access event.</p>
          </div>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={() => void downloadCsv('audits')}>
            <Download size={15} /> Export Audits CSV
          </button>
        </div>
        {audits.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead>
                <tr><th>Time</th><th>Actor</th><th>Action</th><th>Target</th><th>Status</th><th>Details</th></tr>
              </thead>
              <tbody>
                {audits.map((a, i) => (
                  <tr key={i}>
                    <td>{new Date(a.timestamp).toLocaleString()}</td>
                    <td>{a.actor_email || 'system'} <small className="hv-cell-sub">{a.actor_role}</small></td>
                    <td><code>{a.action}</code></td>
                    <td>{a.target_type}:{a.target_id.slice(0, 12)}</td>
                    <td><StatusBadge status={a.status} /></td>
                    <td>{a.details || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="Audit trail empty" description="Administrative activity logs will stream here automatically." />
        )}
      </article>
    );
  }

  return (
    <article className="hv-card">
      <div className="hv-card-head">
        <div>
          <h3>{isSuperAdmin && !selectedHospitalId ? 'Platform Governance Settings' : 'Hospital Operational Settings'}</h3>
          <p>Configure queue policies, OPD slot durations, walk-in intake, and clinical decision-support disclaimers.</p>
        </div>
      </div>
      {notice && <div className="hv-banner-ok">{notice}</div>}
      {settings && (
        <form onSubmit={saveSettings} className="hv-form-grid">
          <label>
            Operational Timezone
            <input value={settings.timezone} onChange={(e) => setSettings({ ...settings, timezone: e.target.value })} />
          </label>
          <label>
            Default OPD Slot Duration (min)
            <input
              type="number"
              min={5}
              max={120}
              value={settings.slot_duration_min}
              onChange={(e) => setSettings({ ...settings, slot_duration_min: Number(e.target.value) })}
            />
          </label>
          <label className="hv-checkbox">
            <input type="checkbox" checked={settings.allow_walkins} onChange={(e) => setSettings({ ...settings, allow_walkins: e.target.checked })} />
            Allow Walk-in Token Issuance
          </label>
          <label className="hv-checkbox">
            <input type="checkbox" checked={settings.emergency_fast_track} onChange={(e) => setSettings({ ...settings, emergency_fast_track: e.target.checked })} />
            Emergency Priority Triage Fast-Track
          </label>
          <label className="hv-checkbox">
            <input type="checkbox" checked={settings.auto_queue_notifications} onChange={(e) => setSettings({ ...settings, auto_queue_notifications: e.target.checked })} />
            Auto-Send Queue Email Alerts
          </label>
          {isSuperAdmin && !selectedHospitalId && (
            <label className="hv-checkbox">
              <input type="checkbox" checked={settings.maintenance_mode} onChange={(e) => setSettings({ ...settings, maintenance_mode: e.target.checked })} />
              Platform Maintenance Banner Active
            </label>
          )}
          <label className="hv-col-span-2">
            Decision-Support Clinical Disclaimer
            <textarea
              rows={2}
              value={settings.clinical_disclaimer}
              onChange={(e) => setSettings({ ...settings, clinical_disclaimer: e.target.value })}
            />
          </label>
          <div className="hv-col-span-2 hv-wizard-footer">
            <button type="submit" className="hv-btn hv-btn-primary">
              <Save size={15} /> Save Settings
            </button>
            <span className="hv-muted"><CheckCircle2 size={14} className="hv-inline-icon" /> Stored securely in MongoDB</span>
          </div>
        </form>
      )}
    </article>
  );
}
