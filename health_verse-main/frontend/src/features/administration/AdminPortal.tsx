import './admin.css';
import {
  Activity,
  BarChart3,
  BedDouble,
  Bell,
  Building2,
  CalendarClock,
  CalendarDays,
  ChevronDown,
  ChevronRight,
  ClipboardCheck,
  DoorOpen,
  FileText,
  FlaskConical,
  Folder,
  FolderOpen,
  Layers,
  LayoutDashboard,
  Lock,
  LogOut,
  type LucideIcon,
  MapPin,
  Menu,
  PlusCircle,
  Radio,
  Settings,
  ShieldCheck,
  Sliders,
  Stethoscope,
  UserCog,
  Users,
  Wrench,
  X,
} from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import type { Workspace } from '../../hooks/useHealthVerse';
import CareWorkspace from '../hospital/CareWorkspace';
import { DashboardOverview } from './components/DashboardOverview';
import { DoctorsStaffView } from './components/DoctorsStaffView';
import { GovernanceAnalyticsView } from './components/GovernanceAnalyticsView';
import { HospitalsDepartmentsView } from './components/HospitalsDepartmentsView';
import { PatientsAppointmentsView } from './components/PatientsAppointmentsView';
import { QueueOperationsView } from './components/QueueOperationsView';
import type { AdminCall, HospitalRecord } from './types';

interface Props {
  auth: Workspace;
  busy: boolean;
  error: string;
  call: AdminCall;
  logout: () => void;
}

interface NavItem {
  id: string;
  label: string;
  icon: LucideIcon;
  superOnly?: boolean;
}

interface NavFolder {
  key: string;
  label: string;
  superOnly?: boolean;
  items: NavItem[];
}

const NAV_FOLDERS: NavFolder[] = [
  {
    key: 'dashboard',
    label: 'Dashboard Overview',
    items: [{ id: 'dashboard', label: 'Executive Summary', icon: LayoutDashboard }],
  },
  {
    key: 'hospitals',
    label: 'Hospital Management',
    items: [
      { id: 'hospitals-all', label: 'All Hospitals', icon: Building2 },
      { id: 'hospitals-add', label: 'Add Hospital', icon: PlusCircle },
      { id: 'hospitals-approvals', label: 'Partner Applications', icon: ClipboardCheck, superOnly: true },
      { id: 'hospitals-departments', label: 'Hospital Departments', icon: Layers },
      { id: 'hospitals-facilities', label: 'Hospital Facilities', icon: Sliders },
    ],
  },
  {
    key: 'doctors',
    label: 'Doctor & Staff',
    items: [
      { id: 'doctors-all', label: 'All Doctors', icon: Stethoscope },
      { id: 'doctors-schedules', label: 'Schedules & Leave', icon: CalendarClock },
      { id: 'staff-all', label: 'Staff Directory', icon: UserCog },
      { id: 'staff-roles', label: 'Roles & Permissions', icon: Lock },
    ],
  },
  {
    key: 'patients',
    label: 'Patients & Bookings',
    items: [
      { id: 'patients-all', label: 'Operational Patients', icon: Users },
      { id: 'patients-access', label: 'Consent Access Requests', icon: ShieldCheck },
      { id: 'appointments-all', label: 'Appointments Desk', icon: CalendarDays },
      { id: 'appointments-slots', label: 'Live Care Slots', icon: Activity },
    ],
  },
  {
    key: 'operations',
    label: 'Queue & Operations',
    items: [
      { id: 'queue-live', label: 'Live Queue Command', icon: Radio },
      { id: 'operations-wards', label: 'Wards & Bed Grid', icon: BedDouble },
      { id: 'operations-rooms', label: 'Consultation Rooms', icon: DoorOpen },
      { id: 'operations-equipment', label: 'Medical Equipment', icon: Wrench },
      { id: 'operations-simpy', label: 'SimPy Staffing Lab', icon: Activity },
    ],
  },
  {
    key: 'governance',
    label: 'Intelligence & Admin',
    items: [
      { id: 'analytics', label: 'Reports & CSV Exports', icon: BarChart3 },
      { id: 'notifications', label: 'Email, SMTP & OTP', icon: Bell },
      { id: 'audits', label: 'Security Audit Logs', icon: FileText },
      { id: 'directory', label: 'OSM Directory Review', icon: MapPin, superOnly: true },
      { id: 'research', label: 'ML & RAG Evaluation', icon: FlaskConical, superOnly: true },
      { id: 'settings', label: 'Settings', icon: Settings },
    ],
  },
];

export default function AdminPortal({ auth, busy, error, call, logout }: Props) {
  const isSuperAdmin = auth.role === 'super_admin';
  const [activeId, setActiveId] = useState('dashboard');
  // All sidebar folders start CLOSED on initial load; opening one automatically closes any other
  const [openFolderKey, setOpenFolderKey] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [hospitals, setHospitals] = useState<HospitalRecord[]>([]);
  const [selectedHospitalId, setSelectedHospitalId] = useState(auth.hospital_id || '');

  const visibleFolders = useMemo(
    () =>
      NAV_FOLDERS.filter((f) => isSuperAdmin || !f.superOnly).map((f) => ({
        ...f,
        items: f.items.filter((item) => isSuperAdmin || !item.superOnly),
      })),
    [isSuperAdmin],
  );

  const activeItem = useMemo(
    () => visibleFolders.flatMap((f) => f.items).find((i) => i.id === activeId) || visibleFolders[0].items[0],
    [activeId, visibleFolders],
  );

  const loadHospitals = useCallback(async () => {
    const rows = await call<HospitalRecord[]>('/admin/hospitals');
    if (rows) {
      setHospitals(rows);
      if (!isSuperAdmin) {
        setSelectedHospitalId((cur) => cur || auth.hospital_id || rows[0]?.id || '');
      }
    }
  }, [auth.hospital_id, call, isSuperAdmin]);

  useEffect(() => {
    void loadHospitals();
  }, [loadHospitals]);

  function navigate(id: string) {
    setActiveId(id);
    const owner = visibleFolders.find((f) => f.items.some((i) => i.id === id));
    if (owner && owner.key !== 'dashboard') {
      setOpenFolderKey(owner.key);
    } else if (id === 'dashboard') {
      setOpenFolderKey(null);
    }
    setSidebarOpen(false);
  }

  function toggleFolder(key: string) {
    setOpenFolderKey((current) => (current === key ? null : key));
  }

  const scopedHospital = hospitals.find((h) => h.id === selectedHospitalId);

  return (
    <div className="hv-admin-shell">
      {sidebarOpen && <div className="hv-drawer-backdrop" onClick={() => setSidebarOpen(false)} aria-hidden="true" />}

      <aside className={`hv-admin-sidebar${sidebarOpen ? ' open' : ''}`} aria-label="Admin Portal navigation">
        <div className="hv-brand-bar">
          <div className="hv-brand-mark">HV</div>
          <div className="hv-brand-text">
            <strong>HealthVerse AI</strong>
            <span>{isSuperAdmin ? 'Platform Super Admin' : 'Hospital Admin Portal'}</span>
          </div>
          <button type="button" className="hv-mobile-close" onClick={() => setSidebarOpen(false)} aria-label="Close sidebar">
            <X size={18} />
          </button>
        </div>

        <nav className="hv-nav-scroll">
          <button
            type="button"
            className={`hv-home-tile${activeId === 'dashboard' ? ' active' : ''}`}
            onClick={() => navigate('dashboard')}
          >
            <LayoutDashboard size={17} />
            <span>Dashboard Home</span>
          </button>

          <div className="hv-folder-divider">Modules &amp; Workspaces</div>

          {visibleFolders
            .filter((f) => f.key !== 'dashboard')
            .map((folder) => {
              const isOpen = openFolderKey === folder.key;
              const containsActive = folder.items.some((item) => item.id === activeId);
              return (
                <div key={folder.key} className={`hv-folder${isOpen ? ' is-open' : ''}${containsActive ? ' has-active' : ''}`}>
                  <button
                    type="button"
                    className={`hv-folder-btn${isOpen ? ' open' : ''}${containsActive ? ' has-active' : ''}`}
                    aria-expanded={isOpen}
                    onClick={() => toggleFolder(folder.key)}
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
            <div className="hv-avatar">{auth.email.slice(0, 2).toUpperCase()}</div>
            <div className="hv-user-meta">
              <strong>{auth.email}</strong>
              <small>{isSuperAdmin ? 'Global Super Admin' : scopedHospital?.name || 'Scoped Hospital'}</small>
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
              <span className="hv-breadcrumb">HealthVerse Operations / {activeItem.label}</span>
              <h1>{activeItem.label}</h1>
            </div>
          </div>

          <div className="hv-topbar-right">
            {isSuperAdmin || hospitals.length > 1 ? (
              <label className="hv-scope-select">
                <span>Hospital Scope</span>
                <select value={selectedHospitalId} onChange={(e) => setSelectedHospitalId(e.target.value)}>
                  {isSuperAdmin && <option value="">All Platform Hospitals</option>}
                  {hospitals.map((h) => (
                    <option key={h.id} value={h.id}>
                      {h.name} ({h.city})
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <div className="hv-scope-pill">
                <Building2 size={14} />
                <span>{scopedHospital?.name || 'No Hospital Assigned Yet'}</span>
              </div>
            )}

            <button type="button" className="hv-btn hv-btn-secondary" onClick={() => navigate('queue-live')}>
              <Radio size={15} /> Live Queue
            </button>
            {busy && <span className="hv-sync-dot" title="Synchronizing with MongoDB Atlas">Syncing</span>}
          </div>
        </header>

        {error && (
          <div className="hv-alert-error" role="alert">
            {error}
          </div>
        )}

        <main className="hv-admin-content" key={`${activeId}:${selectedHospitalId}`}>
          {activeId === 'dashboard' && (
            <DashboardOverview
              call={call}
              isSuperAdmin={isSuperAdmin}
              selectedHospitalId={selectedHospitalId}
              hospitals={hospitals}
              onNavigate={navigate}
            />
          )}

          {(activeId === 'hospitals-all' ||
            activeId === 'hospitals-add' ||
            activeId === 'hospitals-departments' ||
            activeId === 'hospitals-facilities') && (
            <HospitalsDepartmentsView
              mode={activeId}
              call={call}
              isSuperAdmin={isSuperAdmin}
              selectedHospitalId={selectedHospitalId}
              hospitals={hospitals}
              onHospitalsChanged={loadHospitals}
            />
          )}

          {activeId === 'hospitals-approvals' && <CareWorkspace auth={auth} call={call} view="approvals" />}

          {(activeId === 'doctors-all' ||
            activeId === 'doctors-schedules' ||
            activeId === 'staff-all' ||
            activeId === 'staff-roles') && (
            <DoctorsStaffView
              mode={activeId}
              call={call}
              isSuperAdmin={isSuperAdmin}
              selectedHospitalId={selectedHospitalId}
              hospitals={hospitals}
            />
          )}

          {(activeId === 'patients-all' || activeId === 'patients-access' || activeId === 'appointments-all') && (
            <PatientsAppointmentsView
              mode={activeId}
              call={call}
              isSuperAdmin={isSuperAdmin}
              selectedHospitalId={selectedHospitalId}
              hospitals={hospitals}
            />
          )}

          {activeId === 'appointments-slots' && <CareWorkspace auth={auth} call={call} />}

          {(activeId === 'queue-live' ||
            activeId === 'operations-wards' ||
            activeId === 'operations-rooms' ||
            activeId === 'operations-equipment' ||
            activeId === 'operations-simpy') && (
            <QueueOperationsView
              mode={activeId}
              call={call}
              isSuperAdmin={isSuperAdmin}
              selectedHospitalId={selectedHospitalId}
              hospitals={hospitals}
            />
          )}

          {(activeId === 'analytics' ||
            activeId === 'notifications' ||
            activeId === 'audits' ||
            activeId === 'directory' ||
            activeId === 'research' ||
            activeId === 'settings') && (
            <GovernanceAnalyticsView
              mode={activeId}
              call={call}
              isSuperAdmin={isSuperAdmin}
              selectedHospitalId={selectedHospitalId}
            />
          )}
        </main>
      </div>
    </div>
  );
}
