import { useEffect, useState } from 'react';
import { apiRequest } from '../api/client';
import type { AuthSession, HealthStatus, PatientSummary, UserRole } from '../types';

export function useHealthVerse() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [auth, setAuth] = useState<AuthSession | null>(null);
  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [pid, setPid] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function call<T = unknown>(
    path: string,
    opts: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown; form?: boolean } = {}
  ): Promise<T | null> {
    setBusy(true);
    setError('');
    try {
      return await apiRequest<T>(path, { ...opts, token: auth?.access_token });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return null;
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    apiRequest<HealthStatus>('/health')
      .then(setHealth)
      .catch(() => setHealth({ status: 'offline' }));

    apiRequest<PatientSummary[]>('/patients')
      .then((list) => {
        setPatients(list);
        if (list[0]?.Id) setPid(list[0].Id);
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  async function switchDemoRole(role: UserRole) {
    if (role === 'demo') {
      setAuth(null);
      setError('');
      return;
    }
    const qs = pid && role === 'patient' ? `?patient_id=${encodeURIComponent(pid)}` : '';
    const session = await call<AuthSession>(`/auth/demo/${role}${qs}`, { method: 'POST' });
    if (session) setAuth(session);
  }

  return { health, auth, patients, pid, setPid, busy, error, setError, call, switchDemoRole };
}
