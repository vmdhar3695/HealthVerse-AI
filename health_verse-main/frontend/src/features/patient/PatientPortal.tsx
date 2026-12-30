import '../administration/admin.css';
import {
  Activity,
  Bell,
  Building2,
  CalendarCheck2,
  CalendarClock,
  ChevronDown,
  ChevronRight,
  FileText,
  Folder,
  FolderOpen,
  HeartPulse,
  History,
  LayoutDashboard,
  LogOut,
  type LucideIcon,
  Menu,
  Pill,
  SlidersHorizontal,
  Sparkles,
  Stethoscope,
  User,
  X,
} from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import type { Workspace } from '../../hooks/useHealthVerse';
import { PatientAiAssistantView, PatientHealthTrackingView, PatientHealthTwinView, PatientLifestyleSimulatorView } from './components/PatientAiTwinAndTrackingView';
import { PatientAppointmentsView, PatientDashboardView, PatientFindHealthcareAndBookingView } from './components/PatientDashboardAndCareView';
import { PatientFollowUpsView, PatientNotificationsView, PatientProfileAndPrivacyView } from './components/PatientFollowUpsProfileView';
import { PatientConsultationsView, PatientMedicalHistoryView, PatientPrescriptionsView, PatientRecordsView } from './components/PatientRecordsAndClinicalView';
import type { PatientCall, PatientProfileData } from './types';

interface Props {
  auth: Workspace;
  busy: boolean;
  error: string;
  call: PatientCall;
  logout: () => void;
}

interface NavFolder {
  key: string;
  label: string;
  items: { id: string; label: string; icon: LucideIcon }[];
}

const PATIENT_FOLDERS: NavFolder[] = [
  {
    key: 'care',
    label: 'Care & Appointments',
    items: [
      { id: 'find-healthcare', label: 'Find Healthcare', icon: Building2 },
      { id: 'appointments', label: 'Appointments', icon: CalendarCheck2 },
      { id: 'follow-ups', label: 'Follow-ups', icon: CalendarClock },
    ],
  },
  {
    key: 'records',
    label: 'Medical Records',
    items: [
      { id: 'records', label: 'My Medical Records', icon: FileText },
      { id: 'history', label: 'Medical History', icon: History },
      { id: 'prescriptions', label: 'Prescriptions', icon: Pill },
      { id: 'consultations', label: 'Consultations', icon: Stethoscope },
    ],
  },
  {
    key: 'intelligence',
    label: 'AI & HealthTwin',
    items: [
      { id: 'ai-assistant', label: 'AI Health Assistant', icon: Sparkles },
      { id: 'healthtwin', label: 'HealthTwin', icon: HeartPulse },
      { id: 'lifestyle', label: 'Lifestyle Simulator', icon: SlidersHorizontal },
      { id: 'tracking', label: 'Health Tracking', icon: Activity },
    ],
  },
  {
    key: 'account',
    label: 'Alerts & Account',
    items: [
      { id: 'notifications', label: 'Notifications', icon: Bell },
      { id: 'profile', label: 'My Profile & Privacy', icon: User },
    ],
  },
];

export default function PatientPortal({ auth, busy, error, call, logout }: Props) {
  const [activeId, setActiveId] = useState(() => {
    const q = new URLSearchParams(location.search);
    if (q.has('hospital')) return 'appointments';
    if (q.get('panel') === 'privacy') return 'profile';
    return 'dashboard';
  });
  const [openFolderKey, setOpenFolderKey] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [profile, setProfile] = useState<PatientProfileData | null>(null);
  const [unreadCount, setUnreadCount] = useState(0);

  const activeLabel = useMemo(() => {
    if (activeId === 'dashboard') return 'Dashboard';
    return PATIENT_FOLDERS.flatMap((f) => f.items).find((i) => i.id === activeId)?.label || 'Patient Portal';
  }, [activeId]);

  const loadMeta = useCallback(async () => {
    const [prof, notifs] = await Promise.all([
      call<PatientProfileData>('/patient/profile'),
      call<{ unread_count: number }>('/patient/notifications/unread-count'),
    ]);
    if (prof) setProfile(prof);
    if (notifs) setUnreadCount(notifs.unread_count || 0);
  }, [call]);

  useEffect(() => {
    void loadMeta();
  }, [loadMeta]);

  function navigateTo(id: string) {
    setActiveId(id);
    setSidebarOpen(false);
    const parent = PATIENT_FOLDERS.find((f) => f.items.some((i) => i.id === id));
    if (parent) setOpenFolderKey(parent.key);
  }

  function renderMain() {
    switch (activeId) {
      case 'dashboard':
        return <PatientDashboardView call={call} onNavigate={navigateTo} />;
      case 'find-healthcare':
        return <PatientFindHealthcareAndBookingView call={call} onBooked={() => navigateTo('appointments')} />;
      case 'appointments':
        return <PatientAppointmentsView call={call} onBookNew={() => navigateTo('find-healthcare')} />;
      case 'records':
        return <PatientRecordsView call={call} />;
      case 'history':
        return <PatientMedicalHistoryView call={call} />;
      case 'prescriptions':
        return <PatientPrescriptionsView call={call} />;
      case 'consultations':
        return <PatientConsultationsView call={call} />;
      case 'ai-assistant':
        return <PatientAiAssistantView call={call} />;
      case 'healthtwin':
        return <PatientHealthTwinView call={call} />;
      case 'lifestyle':
        return <PatientLifestyleSimulatorView call={call} />;
      case 'tracking':
        return <PatientHealthTrackingView call={call} />;
      case 'follow-ups':
        return <PatientFollowUpsView call={call} />;
      case 'notifications':
        return <PatientNotificationsView call={call} onRefreshBadge={() => void loadMeta()} />;
      case 'profile':
        return <PatientProfileAndPrivacyView call={call} />;
      default:
        return <PatientDashboardView call={call} onNavigate={navigateTo} />;
    }
  }

  return (
    <div className="hv-admin-shell">
      {sidebarOpen && <div className="hv-drawer-backdrop" onClick={() => setSidebarOpen(false)} />}
      <aside className={`hv-admin-sidebar ${sidebarOpen ? 'open' : ''}`}>
        <div className="hv-brand-bar">
          <div className="hv-brand-mark" style={{ background: '#059669' }}>HV</div>
          <div className="hv-brand-text">
            <strong>HealthVerse AI</strong>
            <span>Patient Health Portal</span>
          </div>
          <button type="button" className="hv-mobile-close" onClick={() => setSidebarOpen(false)} aria-label="Close navigation">
            <X size={18} />
          </button>
        </div>

        <nav className="hv-nav-groups" aria-label="Patient Portal Navigation">
          <button
            type="button"
            className={`hv-nav-home ${activeId === 'dashboard' ? 'active' : ''}`}
            onClick={() => navigateTo('dashboard')}
          >
            <LayoutDashboard size={17} />
            <span>Dashboard</span>
          </button>

          {PATIENT_FOLDERS.map((folder) => {
            const isOpen = openFolderKey === folder.key;
            const hasActive = folder.items.some((i) => i.id === activeId);
            return (
              <div key={folder.key} className={`hv-folder ${isOpen ? 'open' : ''}`}>
                <button
                  type="button"
                  className={`hv-folder-trigger ${hasActive ? 'has-active' : ''}`}
                  onClick={() => setOpenFolderKey((prev) => (prev === folder.key ? null : folder.key))}
                  aria-expanded={isOpen}
                >
                  <span className="hv-folder-left">
                    {isOpen ? <FolderOpen size={15} /> : <Folder size={15} />}
                    <span>{folder.label}</span>
                  </span>
                  {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                </button>
                {isOpen && (
                  <div className="hv-folder-menu">
                    {folder.items.map((item) => {
                      const Icon = item.icon;
                      return (
                        <button
                          key={item.id}
                          type="button"
                          className={`hv-nav-item ${activeId === item.id ? 'active' : ''}`}
                          onClick={() => navigateTo(item.id)}
                        >
                          <Icon size={15} />
                          <span>{item.label}</span>
                          {item.id === 'notifications' && unreadCount > 0 && (
                            <span className="hv-nav-count">{unreadCount}</span>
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
          <div className="hv-user-pill">
            <div className="hv-user-avatar">{(profile?.full_name || auth.email || 'P')[0].toUpperCase()}</div>
            <div className="hv-user-meta">
              <strong>{profile?.full_name || auth.email}</strong>
              <span>ID: {profile?.patient_code || 'Patient'}</span>
            </div>
          </div>
          <button type="button" className="hv-signout-btn" onClick={logout}>
            <LogOut size={15} />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      <main className="hv-admin-content">
        <header className="hv-topbar">
          <div className="hv-topbar-left">
            <button type="button" className="hv-menu-trigger" onClick={() => setSidebarOpen(true)} aria-label="Open menu">
              <Menu size={20} />
            </button>
            <div>
              <div className="hv-breadcrumb">HealthVerse Patient Portal / {activeLabel}</div>
              <h1>{activeLabel}</h1>
            </div>
          </div>
          <div className="hv-topbar-right">
            <button type="button" className="hv-btn hv-btn-secondary hv-btn-sm" onClick={() => navigateTo('notifications')}>
              <Bell size={14} /> Alerts {unreadCount > 0 ? `(${unreadCount})` : ''}
            </button>
            <button type="button" className="hv-btn hv-btn-primary hv-btn-sm" onClick={() => navigateTo('ai-assistant')}>
              <Sparkles size={14} /> Ask AI
            </button>
            {busy && <span className="hv-sync-pill">Syncing…</span>}
          </div>
        </header>

        {error && <div className="hv-banner-err" role="alert">{error}</div>}
        {renderMain()}
      </main>
    </div>
  );
}
