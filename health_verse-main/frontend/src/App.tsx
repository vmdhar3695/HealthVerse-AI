import { lazy, Suspense, useEffect, useState } from 'react';
import { useHealthVerse } from './hooks/useHealthVerse';
import MainLayout from './layouts/MainLayout';
import LandingPage from './pages/LandingPage';
import SignIn from './pages/SignIn';
const AppRoutes = lazy(() => import('./routes/AppRoutes'));
const PublicCare = lazy(() => import('./pages/PublicCare'));
const AcceptInvite = lazy(() => import('./pages/AcceptInvite'));
const AdminPortal = lazy(() => import('./features/administration/AdminPortal'));
const DoctorPortal = lazy(() => import('./features/doctor/DoctorPortal'));
const PatientPortal = lazy(() => import('./features/patient/PatientPortal'));
const CareWorkspace = lazy(() => import('./features/hospital/CareWorkspace'));

const labels = {
  'Hospital Application': 'ఆసుపత్రి దరఖాస్తు',
  'HealthTwin': 'హెల్త్‌ట్విన్', 'Health Passport': 'హెల్త్ పాస్‌పోర్ట్',
  'Find Healthcare': 'వైద్య సేవలు', 'Appointments': 'అపాయింట్‌మెంట్లు', 'Privacy & Consent': 'గోప్యత & అనుమతి',
  'Hospital Operations': 'ఆసుపత్రి నిర్వహణ', 'Platform Governance': 'వేదిక నిర్వహణ', 'Research': 'పరిశోధన',
  'Staff Registration': 'సిబ్బంది నమోదు',
};

const portals = {
  patient: { name: 'Patient workspace', tabs: ['HealthTwin', 'Health Passport', 'Appointments', 'Find Healthcare', 'Privacy & Consent'] },
  doctor: { name: 'Doctor workspace', tabs: ['Appointments', 'HealthTwin', 'Health Passport'] },
  admin: { name: 'Hospital workspace', tabs: ['Appointments', 'Hospital Operations'] },
  super_admin: { name: 'Platform administration', tabs: ['Platform Governance', 'Research'] },
};

const internalTabs: Record<string, string> = {
  'Find Healthcare': 'Rural Healthcare', 'Hospital Operations': 'Smart Hospital',
  'Platform Governance': 'Super Admin', Research: 'Evaluation',
};

export default function App() {
  const app = useHealthVerse();
  const [tab, setTab] = useState(() => {
    const query = new URLSearchParams(location.search);
    if (query.has('hospital')) return 'Appointments';
    if (query.get('panel') === 'privacy') return 'Privacy & Consent';
    return '';
  });
  const [lang, setLang] = useState<'en' | 'te'>('en');
  const [largeText, setLargeText] = useState(false);
  const [applicationMessage, setApplicationMessage] = useState('');
  const [result, setResult] = useState<unknown>(null);
  const path = location.pathname.replace(/\/$/, '') || '/';
  useEffect(() => {
    if (app.auth && ['/login', '/register'].includes(path)) history.replaceState(null, '', '/workspace');
  }, [app.auth, path]);
  useEffect(() => {
    setResult(null);
    setApplicationMessage('');
  }, [app.auth?.sub]);
  if (path === '/accept-invite') return <Suspense fallback={<p className="page-loading" role="status">Verifying invitation…</p>}>
    <AcceptInvite />
  </Suspense>;
  if (path === '/find-care') return <Suspense fallback={<p className="page-loading" role="status">Opening the care directory</p>}>
    <PublicCare busy={app.busy} error={app.error} call={app.call} />
  </Suspense>;
  if (path === '/') return <LandingPage signedIn={Boolean(app.auth)} />;
  if (app.loading) return <div className="page-loading" role="status">Opening HealthVerse…</div>;
  if (!app.auth || app.auth.role === 'demo') {
    return <SignIn initialMode={path === '/register' ? 'register' : 'login'} identity={app.identity} error={app.error} logout={app.logout} retrySession={app.retrySession} />;
  }
  const role = app.auth.role;
  const applicationRoute = path === '/hospital-application';
  const staffRoute = path === '/administration/staff/new';
  if ((staffRoute && role !== 'super_admin') || (applicationRoute && role !== 'patient')) return <div className="page-loading">This page is unavailable. <a href="/workspace">Return to your workspace</a></div>;
  if (role === 'admin' || role === 'super_admin') return <Suspense fallback={<div className="page-loading" role="status">Opening administration</div>}>
    <AdminPortal key={app.auth.sub} auth={app.auth} call={app.call} busy={app.busy} error={app.error} logout={app.logout} />
  </Suspense>;
  if (role === 'doctor') return <Suspense fallback={<div className="page-loading" role="status">Opening doctor clinical workspace</div>}>
    <DoctorPortal key={app.auth.sub} auth={app.auth} call={app.call} busy={app.busy} error={app.error} logout={app.logout} />
  </Suspense>;
  if (role === 'patient' && !applicationRoute && !staffRoute) return <Suspense fallback={<div className="page-loading" role="status">Opening patient health portal</div>}>
    <PatientPortal key={app.auth.sub} auth={app.auth} call={app.call} busy={app.busy} error={app.error} logout={app.logout} />
  </Suspense>;
  const portal = portals[role];
  const tabNames = staffRoute ? ['Staff Registration', ...portal.tabs] : applicationRoute ? ['Hospital Application', ...portal.tabs] : portal.tabs;
  const active = tabNames.includes(tab) ? tab : tabNames[0];
  const tabs = tabNames.map((id) => ({ id, en: id, te: labels[id as keyof typeof labels] }));

  return <MainLayout key={app.auth.sub} tabs={tabs} activeTab={active} workspace={portal.name}
    onSelectTab={(id) => { setTab(id); setResult(null); app.setError(''); }}
    lang={lang} onToggleLang={() => setLang(lang === 'en' ? 'te' : 'en')}
    largeText={largeText} onToggleLargeText={() => setLargeText(!largeText)} onLogout={app.logout}>
    {app.error && <p role="alert" className="error">{app.error}</p>}
    <Suspense fallback={<p role="status">Loading workspace…</p>}>
    {active === 'Hospital Application' ? <section>
      <h2>Apply to become a partner hospital</h2>
      <form className="care-form" onSubmit={async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const result = await app.call('/care/applications', { method: 'POST', body: Object.fromEntries(new FormData(form)) });
        if (result) { form.reset(); setApplicationMessage('Your application was submitted for review.'); }
      }}>
        <label>Hospital name<input name="name" required minLength={2} maxLength={120} /></label>
        <label>City or district<input name="city" required minLength={2} maxLength={120} /></label>
        <label>Registration number<input name="registration_number" required minLength={3} maxLength={100} /></label>
        <label>Services<textarea name="services" required minLength={3} maxLength={1000} /></label>
        <button disabled={app.busy}>Submit application</button>
      </form>
      {applicationMessage && <p role="status" className="success-note">{applicationMessage}</p>}
    </section> : active === 'Appointments' || active === 'Staff Registration' 
      ? <CareWorkspace auth={app.auth} call={app.call} />
      : <AppRoutes key={active} role={role} tab={internalTabs[active] || active} pid={app.pid} setPid={app.setPid}
        patients={app.patients} busy={app.busy} call={app.call} onResult={setResult} />}
    </Suspense>
    {result !== null && typeof result === 'object' && 'resourceType' in result && (
      <section><a className="btn-primary" download="health-passport.json" href={'data:application/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(result))}>Download health passport</a></section>
    )}
  </MainLayout>;
}
