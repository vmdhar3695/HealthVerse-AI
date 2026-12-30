import '../administration/admin.css';
import {
  Activity,
  BarChart3,
  Bell,
  Building2,
  CalendarClock,
  CalendarDays,
  ChevronDown,
  ChevronRight,
  FileSearch,
  Folder,
  FolderOpen,
  LayoutDashboard,
  LogOut,
  type LucideIcon,
  Menu,
  Pill,
  Radio,
  Settings,
  Sparkles,
  Stethoscope,
  Users,
  X,
} from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import type { Workspace } from '../../hooks/useHealthVerse';
import {
  DoctorConsultationsView,
  DoctorPrescriptionsAndFollowUpsView,
  DoctorScheduleAdminSyncView,
} from './components/DoctorClinicalOpsView';
import { DoctorAppointmentsView, DoctorDashboardView, DoctorLiveQueueView } from './components/DoctorOverviewViews';
import { DoctorPatientsView, DoctorReportsAndAiView } from './components/DoctorPatientsRecordsView';
import type { DoctorCall, DoctorProfile } from './types';

interface Props {
  auth: Workspace;
  busy: boolean;
  error: string;
  call: DoctorCall;
  logout: () => void;
}

interface NavFolder {
  key: string;
  label: string;
  items: { id: string; label: string; icon: LucideIcon }[];
}

const DOC_FOLDERS: NavFolder[] = [
  {
    key: 'appointments',
    label: 'Appointments',
    items: [
      { id: 'appointments-today', label: "Today's Appointments", icon: CalendarDays },
      { id: 'appointments-upcoming', label: 'Upcoming & Pending', icon: CalendarClock },
      { id: 'appointments-calendar', label: 'Appointment Calendar', icon: Activity },
    ],
  },
  {
    key: 'patients',
    label: 'Patients & Queue',
    items: [
      { id: 'patients', label: 'My Patients', icon: Users },
      { id: 'queue-live', label: 'Live Queue', icon: Radio },
    ],
  },
  {
    key: 'records',
    label: 'Medical Records & AI',
    items: [
      { id: 'records', label: 'Uploaded Reports', icon: FileSearch },
      { id: 'ai-assistant', label: 'AI Health Assistant', icon: Sparkles },
    ],
  },
  {
    key: 'clinical',
    label: 'Clinical Care',
    items: [
      { id: 'consultations', label: 'Consultations', icon: Stethoscope },
      { id: 'prescriptions', label: 'Prescriptions & PDF', icon: Pill },
      { id: 'follow-ups', label: 'Follow-ups', icon: CalendarClock },
    ],
  },
  {
    key: 'workspace',
    label: 'Schedule & Workspace',
    items: [
      { id: 'schedule', label: 'My Schedule & Leave', icon: CalendarClock },
      { id: 'notifications', label: 'Notifications', icon: Bell },
      { id: 'analytics', label: 'Clinical Analytics', icon: BarChart3 },
      { id: 'profile', label: 'Profile & Settings', icon: Settings },
    ],
  },
];

export default function DoctorPortal({ auth, busy, error, call, logout }: Props) {
  const [activeId, setActiveId] = useState('dashboard');
  const [openFolderKey, setOpenFolderKey] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [profile, setProfile] = useState<DoctorProfile | null>(null);
  const [selectedHospitalId, setSelectedHospitalId] = useState(auth.hospital_id || '');
  const [unreadCount, setUnreadCount] = useState(0);
  const [contextPatientId, setContextPatientId] = useState('');
  const [contextAppointmentId, setContextAppointmentId] = useState('');

  const activeLabel = useMemo(() => {
    if (activeId === 'dashboard') return 'Dashboard';
    return DOC_FOLDERS.flatMap((f) => f.items).find((i) => i.id === activeId)?.label || 'Doctor Workspace';
  }, [activeId]);

  const loadMeta = useCallback(async () => {
    const [prof, notifs] = await Promise.all([
      call<DoctorProfile>('/doctor/profile'),
      call<{ unread_count: number }>('/doctor/notifications'),
    ]);
    if (prof) {
      setProfile(prof);
      if (!selectedHospitalId && prof.hospitals?.[0]) {
        setSelectedHospitalId(prof.hospitals[0].id);
      }
    }
    if (notifs) setUnreadCount(notifs.unread_count || 0);
  }, [call, selectedHospitalId]);

  useEffect(() => {
    void loadMeta();
  }, [loadMeta]);

  function navigate(id: string) {
    setActiveId(id);
    const owner = DOC_FOLDERS.find((f) => f.items.some((i) => i.id === id));
    setOpenFolderKey(owner ? owner.key : null);
    setSidebarOpen(false);
  }

  function startConsultationFor(patientId: string, appointmentId?: string) {
    if (patientId) setContextPatientId(patientId);
    setContextAppointmentId(appointmentId || '');
    navigate('consultations');
  }

  function openPatient(patientId: string) {
    setContextPatientId(patientId);
    navigate('patients');
  }

  const hospitals = profile?.hospitals || [];
  const currentHospital = hospitals.find((h) => h.id === selectedHospitalId) || hospitals[0];

  return (
    <div className="hv-admin-shell">
      {sidebarOpen && <div className="hv-drawer-backdrop" onClick={() => setSidebarOpen(false)} aria-hidden="true" />}

      <aside className={`hv-admin-sidebar${sidebarOpen ? ' open' : ''}`} aria-label="Doctor Portal navigation">
        <div className="hv-brand-bar">
          <div className="hv-brand-mark">HV</div>
          <div className="hv-brand-text">
            <strong>HealthVerse AI</strong>
            <span>Doctor Clinical Portal</span>
          </div>
          <button type="button" className="hv-mobile-close" onClick={() => setSidebarOpen(false)} aria-label="Close sidebar">
            <X size={18} />
          </button>
        </div>

        <nav className="hv-nav-scroll">
          <button type="button" className={`hv-home-tile${activeId === 'dashboard' ? ' active' : ''}`} onClick={() => navigate('dashboard')}>
            <LayoutDashboard size={17} />
            <span>Dashboard Home</span>
          </button>

          <div className="hv-folder-divider">Clinical Modules</div>

          {DOC_FOLDERS.map((folder) => {
            const isOpen = openFolderKey === folder.key;
            const containsActive = folder.items.some((item) => item.id === activeId);
            return (
              <div key={folder.key} className={`hv-folder${isOpen ? ' is-open' : ''}${containsActive ? ' has-active' : ''}`}>
                <button
                  type="button"
                  className={`hv-folder-btn${isOpen ? ' open' : ''}${containsActive ? ' has-active' : ''}`}
                  aria-expanded={isOpen}
                  onClick={() => setOpenFolderKey((cur) => (cur === folder.key ? null : folder.key))}
                >
                  <span className="hv-folder-left">
                    {isOpen ? <FolderOpen size={15} /> : <Folder size={15} />}
                    <span>{folder.label}</span>
                  </span>
                  {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                </button>

                {isOpen && (
                  <div className="hv-folder-items">
                    {folder.items.map((item) => {
                      const Icon = item.icon;
                      return (
                        <button
                          key={item.id}
                          type="button"
                          className={`hv-nav-item${activeId === item.id ? ' active' : ''}`}
                          onClick={() => navigate(item.id)}
                        >
                          <Icon size={15} />
                          <span>{item.label}</span>
                          {item.id === 'notifications' && unreadCount > 0 && (
                            <span style={{ marginLeft: 'auto', background: '#2563eb', color: '#fff', borderRadius: 999, padding: '0 6px', fontSize: '0.7rem' }}>
                              {unreadCount}
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </nav>

        <div className="hv-sidebar-foot">
          <div className="hv-user-card">
            <div className="hv-avatar">{(profile?.full_name || auth.email).slice(0, 2).toUpperCase()}</div>
            <div className="hv-user-meta">
              <strong>{profile?.full_name || auth.email}</strong>
              <small>{profile?.specialization || 'Doctor'} · {currentHospital?.name || 'Partner Hospital'}</small>
            </div>
          </div>
          <button type="button" className="hv-logout-btn" onClick={logout}>
            <LogOut size={15} /> Sign out
          </button>
        </div>
      </aside>

      <div className="hv-admin-main">
        <header className="hv-topbar">
          <div className="hv-topbar-left">
            <button type="button" className="hv-menu-trigger" onClick={() => setSidebarOpen(true)} aria-label="Open menu">
              <Menu size={19} />
            </button>
            <div>
              <span className="hv-breadcrumb">Doctor Portal / {activeLabel}</span>
              <h1>{activeLabel}</h1>
            </div>
          </div>

          <div className="hv-topbar-right">
            {hospitals.length > 1 ? (
              <label className="hv-scope-select">
                <span>Hospital</span>
                <select value={selectedHospitalId} onChange={(e) => setSelectedHospitalId(e.target.value)}>
                  <option value="">All Assigned Hospitals</option>
                  {hospitals.map((h) => (
                    <option key={h.id} value={h.id}>{h.name} ({h.city})</option>
                  ))}
                </select>
              </label>
            ) : (
              <div className="hv-scope-pill">
                <Building2 size={14} />
                <span>{currentHospital?.name || 'Clinical Workspace'}</span>
              </div>
            )}

            <button type="button" className="hv-btn hv-btn-secondary" onClick={() => navigate('notifications')}>
              <Bell size={15} /> {unreadCount > 0 ? `Alerts (${unreadCount})` : 'Alerts'}
            </button>
            {busy && <span className="hv-sync-dot">Syncing</span>}
          </div>
        </header>

        {error && <div className="hv-alert-error" role="alert">{error}</div>}

        <main className="hv-admin-content" key={`${activeId}:${selectedHospitalId}`}>
          {activeId === 'dashboard' && (
            <DoctorDashboardView
              call={call}
              selectedHospitalId={selectedHospitalId}
              onNavigate={navigate}
              onStartConsultationFor={startConsultationFor}
              onOpenPatient={openPatient}
            />
          )}

          {(activeId === 'appointments-today' || activeId === 'appointments-upcoming' || activeId === 'appointments-calendar') && (
            <DoctorAppointmentsView
              initialFilter={activeId === 'appointments-calendar' ? 'calendar' : activeId === 'appointments-upcoming' ? 'upcoming' : 'today'}
              call={call}
              selectedHospitalId={selectedHospitalId}
              onStartConsultationFor={startConsultationFor}
              onOpenPatient={openPatient}
            />
          )}

          {activeId === 'patients' && (
            <DoctorPatientsView
              initialPatientId={contextPatientId}
              call={call}
              selectedHospitalId={selectedHospitalId}
              onStartConsultationFor={startConsultationFor}
            />
          )}

          {activeId === 'queue-live' && (
            <DoctorLiveQueueView
              call={call}
              selectedHospitalId={selectedHospitalId}
              onStartConsultationFor={startConsultationFor}
            />
          )}

          {(activeId === 'records' || activeId === 'ai-assistant') && (
            <DoctorReportsAndAiView mode={activeId} call={call} selectedHospitalId={selectedHospitalId} />
          )}

          {activeId === 'consultations' && (
            <DoctorConsultationsView
              initialPatientId={contextPatientId}
              initialAppointmentId={contextAppointmentId}
              call={call}
              selectedHospitalId={selectedHospitalId}
              onNavigate={navigate}
            />
          )}

          {(activeId === 'prescriptions' || activeId === 'follow-ups') && (
            <DoctorPrescriptionsAndFollowUpsView mode={activeId} call={call} selectedHospitalId={selectedHospitalId} />
          )}

          {(activeId === 'schedule' || activeId === 'notifications' || activeId === 'analytics' || activeId === 'profile') && (
            <DoctorScheduleAdminSyncView mode={activeId} call={call} selectedHospitalId={selectedHospitalId} />
          )}
        </main>
      </div>
    </div>
  );
}
