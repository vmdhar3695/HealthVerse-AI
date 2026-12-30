import React, { useState } from 'react';
import EvaluationPanel from '../../features/evaluation/EvaluationPanel';
import type { FacilityItem, SuperAdminOverview, UserAccount } from '../../types';

interface Props {
  tab: string;
  busy: boolean;
  call: <T = unknown>(path: string, opts?: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown }) => Promise<T | null>;
}

export default function SuperAdminDashboard({ tab, busy, call }: Props) {
  const [overview, setOverview] = useState<SuperAdminOverview | null>(null);
  const [users, setUsers] = useState<UserAccount[]>([]);
  const [flaggedFacilities, setFlaggedFacilities] = useState<FacilityItem[]>([]);
  const [audits, setAudits] = useState<unknown[]>([]);
  const [ragEval, setRagEval] = useState<unknown>(null);

  return (
    <>
      <section>
        <p className="meta-line">
          <b>Super Admin Governance Portal:</b> Review accounts, directory entries, research evaluations and access logs.
        </p>
      </section>

      {tab === 'Super Admin' && (
        <>
          <section>
            <h2>Platform Telemetry &amp; Quick Controls</h2>
            <button disabled={busy} onClick={async () => setOverview(await call<SuperAdminOverview>('/super-admin/overview'))}>
              Load Platform Overview
            </button>
            <button disabled={busy} onClick={async () => setUsers((await call<UserAccount[]>('/super-admin/users')) || [])}>
              Load User Accounts
            </button>
            <button
              disabled={busy}
              onClick={async () => setFlaggedFacilities((await call<FacilityItem[]>('/super-admin/facilities/manual-review?limit=15')) || [])}
            >
              Review Flagged OSM Facilities
            </button>
            <button disabled={busy} onClick={async () => setAudits((await call<unknown[]>('/audit-logs?limit=30')) || [])}>
              Load Audit Trail
            </button>
            <button disabled={busy} onClick={async () => setRagEval(await call('/super-admin/rag/evaluate', { method: 'POST' }))}>
              Run Live RAG Evaluation
            </button>

            {overview && (
              <div className="risk-grid" style={{ marginTop: 14 }}>
                <article className="risk-card">
                  <strong>Atlas Database</strong>
                  <p><b>{overview.database}</b> · {Object.keys(overview.collections).length} collections</p>
                  <small>{overview.model_artifacts.length} trained .joblib artifacts</small>
                </article>
                <article className="risk-card">
                  <strong>Security &amp; Consent</strong>
                  <p>Active consents: <b>{overview.active_consents}</b></p>
                  <small>Denied access attempts logged: {overview.denied_access_events}</small>
                </article>
                <article className="risk-card">
                  <strong>OSM Data Curation</strong>
                  <p>Flagged manual_review: <b>{overview.manual_review_facilities}</b></p>
                  <small>Users by role: {JSON.stringify(overview.users_by_role)}</small>
                </article>
              </div>
            )}
          </section>

          {ragEval && (
            <section>
              <h3>Live RAG Evaluation Result</h3>
              <pre>{JSON.stringify(ragEval, null, 2)}</pre>
            </section>
          )}

          {users.length > 0 && (
            <section>
              <h3>Registered &amp; Demo Users ({users.length})</h3>
              {users.map((u) => (
                <div key={u.id} className="queue-row">
                  <span><b>{u.email}</b> · {u.full_name || 'User'} · Current role: <b>{u.role}</b></span>

                </div>
              ))}
            </section>
          )}

          {flaggedFacilities.length > 0 && (
            <section>
              <h3>Flagged OSM Facilities (`manual_review`)</h3>
              {flaggedFacilities.map((f) => (
                <div key={f.source_id} className="queue-row">
                  <span>
                    <b>{f.properties?.name || 'Unnamed'}</b> ({f.properties?.source_state_ut || 'India'}) · {f.source_id}
                  </span>
                  <div>
                    <button
                      className="mini-btn"
                      onClick={async () => {
                        await call(`/super-admin/facilities/${encodeURIComponent(f.source_id || '')}/category`, {
                          method: 'PATCH',
                          body: { cleaned_category: 'clinic' },
                        });
                        setFlaggedFacilities((await call<FacilityItem[]>('/super-admin/facilities/manual-review?limit=15')) || []);
                      }}
                    >
                      Approve as Clinic
                    </button>
                    <button
                      className="mini-btn"
                      onClick={async () => {
                        await call(`/super-admin/facilities/${encodeURIComponent(f.source_id || '')}/category`, {
                          method: 'PATCH',
                          body: { cleaned_category: 'excluded' },
                        });
                        setFlaggedFacilities((await call<FacilityItem[]>('/super-admin/facilities/manual-review?limit=15')) || []);
                      }}
                    >
                      Exclude
                    </button>
                  </div>
                </div>
              ))}
            </section>
          )}

          {audits.length > 0 && (
            <section>
              <h3>System Audit Logs ({audits.length})</h3>
              <pre>{JSON.stringify(audits, null, 2)}</pre>
            </section>
          )}
        </>
      )}

      {tab === 'Evaluation' && <EvaluationPanel busy={busy} call={call} />}
    </>
  );
}
