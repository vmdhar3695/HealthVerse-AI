import React, { useState } from 'react';
import type { ConsentRecord } from '../../types';

interface Props {
  pid: string;
  busy: boolean;
  call: <T = unknown>(path: string, opts?: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown }) => Promise<T | null>;
  onResult: (data: unknown) => void;
}

export default function PrivacyPanel({ pid, busy, call, onResult }: Props) {
  const [consents, setConsents] = useState<ConsentRecord[]>([]);
  const [auditLogs, setAuditLogs] = useState<unknown[]>([]);

  return (
    <section>
      <h2>Consent Management, RBAC Proof &amp; Audit Logs</h2>
      <p className="meta-line">
        Switch the header role to <b>Doctor</b> to test consent gating: access is blocked (403) until active consent is granted below.
      </p>
      <button
        disabled={!pid || busy}
        onClick={async () => {
          await call('/consents', { method: 'POST', body: { patient_id: pid, grantee_email: '*' } });
          setConsents((await call<ConsentRecord[]>('/consents/' + pid)) || []);
        }}
      >
        Grant Doctor Consent
      </button>
      <button disabled={!pid || busy} onClick={async () => setConsents((await call<ConsentRecord[]>('/consents/' + pid)) || [])}>
        Load Patient Consents
      </button>
      <button disabled={busy} onClick={async () => setAuditLogs((await call<unknown[]>('/audit-logs')) || [])}>
        Load Audit Logs
      </button>
      <button disabled={!pid || busy} onClick={async () => onResult(await call(`/patients/${pid}/user-data`, { method: 'DELETE' }))}>
        Delete User-Added Data
      </button>

      {consents.length > 0 && (
        <div>
          <h3>Consents</h3>
          {consents.map((c) => (
            <div key={c.id} className="queue-row">
              <span>{c.id.slice(0, 8)} · Doctor ({c.grantee_email}) · {c.active ? 'ACTIVE' : 'REVOKED'}</span>
              {c.active && (
                <button
                  className="mini-btn"
                  onClick={async () => {
                    await call('/consents/' + c.id, { method: 'DELETE' });
                    setConsents((await call<ConsentRecord[]>('/consents/' + pid)) || []);
                  }}
                >
                  Revoke
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {auditLogs.length > 0 && (
        <div>
          <h3>Recent Audit Logs ({auditLogs.length})</h3>
          <pre>{JSON.stringify(auditLogs.slice(0, 15), null, 2)}</pre>
        </div>
      )}
    </section>
  );
}
