import React from 'react';
import AdminDashboard from '../pages/admin/AdminDashboard';
import DoctorDashboard from '../pages/doctor/DoctorDashboard';
import PatientDashboard from '../pages/patient/PatientDashboard';
import SuperAdminDashboard from '../pages/super-admin/SuperAdminDashboard';
import type { PatientSummary, UserRole } from '../types';

interface Props {
  role: UserRole;
  tab: string;
  pid: string;
  setPid: (id: string) => void;
  patients: PatientSummary[];
  busy: boolean;
  call: <T = unknown>(path: string, opts?: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown; form?: boolean }) => Promise<T | null>;
  onResult: (data: unknown) => void;
}

export default function AppRoutes({ role, tab, pid, setPid, patients, busy, call, onResult }: Props) {
  if (role === 'super_admin') {
    return <SuperAdminDashboard tab={tab} busy={busy} call={call} />;
  }
  if (role === 'doctor') {
    return <DoctorDashboard tab={tab} pid={pid} setPid={setPid} patients={patients} busy={busy} call={call} onResult={onResult} />;
  }
  if (role === 'admin') {
    return <AdminDashboard tab={tab} busy={busy} call={call} onResult={onResult} />;
  }
  return <PatientDashboard tab={tab} pid={pid} setPid={setPid} patients={patients} busy={busy} call={call} onResult={onResult} />;
}
