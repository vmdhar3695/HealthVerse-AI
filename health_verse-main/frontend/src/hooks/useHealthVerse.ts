import { useCallback, useEffect, useState } from 'react';
import { onIdTokenChanged, signOut, type User } from '@firebase/auth';
import { apiRequest, ApiRequestError, type RequestOptions } from '../api/client';
import { firebaseAuth } from '../api/firebase';
import type { PatientSummary, UserRole } from '../types';

export interface Workspace {
  sub: string;
  email: string;
  role: UserRole;
  patient_id?: string;
  hospital_id?: string;
}

export function useHealthVerse() {
  const [identity, setIdentity] = useState<User | null>(null);
  const [auth, setAuth] = useState<Workspace | null>(null);
  const [loading, setLoading] = useState(Boolean(firebaseAuth));
  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [pid, setPid] = useState('');
  const [pending, setPending] = useState(0);
  const [error, setError] = useState('');
  const [sessionAttempt, setSessionAttempt] = useState(0);

  useEffect(() => {
    if (!firebaseAuth) return;
    let generation = 0;
    const unsubscribe = onIdTokenChanged(firebaseAuth, async (user) => {
      const version = ++generation;
      setIdentity(user);
      setAuth((current) => user && current?.sub === user.uid ? current : null);
      if (!user) {
        setPatients([]);
        setPid('');
      }
      try {
        const session = user?.emailVerified
          ? await apiRequest<Workspace>('/auth/session', { method: 'POST', token: await user.getIdToken() })
          : null;
        if (version !== generation) return;
        setAuth(session);
        setPid((current) => session?.patient_id || (session ? current : ''));
        setError('');
      } catch (cause) {
        if (version !== generation) return;
        if (cause instanceof ApiRequestError && cause.code === 'workspace_data_unavailable') {
          setError('Your workspace data is temporarily unavailable. Your sign-in is still active.');
          return;
        }
        if (cause instanceof ApiRequestError && cause.code === 'workspace_service_unavailable') {
          setError('The workspace service is temporarily unavailable. Your sign-in is still active.');
          return;
        }
        setAuth(null);
        setError('You are signed in, but we couldn’t open your workspace. Please try again.');
      } finally {
        if (version === generation) setLoading(false);
      }
    });
    return () => { generation++; unsubscribe(); };
  }, [sessionAttempt]);

  const call = useCallback(async <T,>(path: string, opts: RequestOptions = {}): Promise<T | null> => {
    setPending((count) => count + 1);
    setError('');
    try {
      return await apiRequest<T>(path, { ...opts, token: await firebaseAuth?.currentUser?.getIdToken() });
    } catch (cause) {
      if (cause instanceof ApiRequestError && cause.code === 'workspace_data_unavailable') {
        setError('Workspace data is temporarily unavailable. Please try again later.');
        return null;
      }
      setError(cause instanceof ApiRequestError && cause.detail ? cause.detail : 'We couldn’t complete that action. Please try again.');
      return null;
    } finally {
      setPending((count) => count - 1);
    }
  }, []);

  const refreshPatients = useCallback(async () => {
    if (auth?.role !== 'doctor') return;
    const list = await call<PatientSummary[]>('/patients');
    if (!list) return;
    setPatients(list);
    setPid((current) => list.some((patient) => patient.Id === current) ? current : list[0]?.Id || '');
  }, [auth?.role, call]);

  useEffect(() => { void refreshPatients(); }, [refreshPatients]);

  return {
    auth, identity, loading, patients, pid, setPid, refreshPatients, call, error, setError, busy: pending > 0,
    retrySession: () => { setLoading(true); setSessionAttempt((attempt) => attempt + 1); },
    logout: () => firebaseAuth && signOut(firebaseAuth),
  };
}
