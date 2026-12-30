import React, { useState } from 'react';
import { useHealthVerse } from './hooks/useHealthVerse';
import MainLayout, { type TabItem } from './layouts/MainLayout';
import AppRoutes from './routes/AppRoutes';
import type { UserRole } from './types';

const ALL_TABS: TabItem[] = [
  { id: 'HealthTwin', en: 'HealthTwin', te: 'హెల్త్‌ట్విన్' },
  { id: 'Health Passport', en: 'Health Passport', te: 'హెల్త్ పాస్‌పోర్ట్' },
  { id: 'Rural Healthcare', en: 'Rural Healthcare', te: 'గ్రామీణ వైద్య సేవలు' },
  { id: 'Smart Hospital', en: 'Smart Hospital', te: 'స్మార్ట్ హాస్పిటల్' },
  { id: 'Privacy & Consent', en: 'Privacy & Consent', te: 'గోప్యత & అనుమతి' },
  { id: 'Evaluation', en: 'Evaluation (E1-E7)', te: 'మూల్యాంకనం' },
];

export default function App() {
  const { health, auth, patients, pid, setPid, busy, error, setError, call, switchDemoRole } = useHealthVerse();
  const [tab, setTab] = useState('HealthTwin');
  const [lang, setLang] = useState<'en' | 'te'>('en');
  const [largeText, setLargeText] = useState(false);
  const [result, setResult] = useState<unknown>(null);

  const role: UserRole = auth?.role || 'demo';
  const visibleTabs =
    role === 'doctor'
      ? ALL_TABS.filter((t) => ['HealthTwin', 'Health Passport'].includes(t.id))
      : role === 'admin'
        ? ALL_TABS.filter((t) => ['Smart Hospital', 'Evaluation'].includes(t.id))
        : ALL_TABS;

  const activeTab = visibleTabs.some((t) => t.id === tab) ? tab : visibleTabs[0].id;

  return (
    <MainLayout
      tabs={visibleTabs}
      activeTab={activeTab}
      onSelectTab={(id) => {
        setTab(id);
        setResult(null);
        setError('');
      }}
      lang={lang}
      onToggleLang={() => setLang(lang === 'en' ? 'te' : 'en')}
      largeText={largeText}
      onToggleLargeText={() => setLargeText(!largeText)}
      health={health}
      auth={auth}
      onSwitchRole={async (r) => {
        await switchDemoRole(r);
        setResult(null);
        if (r === 'admin') setTab('Smart Hospital');
        else if (r === 'doctor') setTab('HealthTwin');
      }}
    >
      <AppRoutes
        role={role}
        tab={activeTab}
        pid={pid}
        setPid={setPid}
        patients={patients}
        busy={busy}
        call={call}
        onResult={setResult}
      />

      {busy && <p>Processing…</p>}
      {error && <p role="alert" className="error">{error}</p>}
      {result !== null && !Array.isArray(result) && (
        <section>
          <h2>Output</h2>
          <pre>{JSON.stringify(result, null, 2)}</pre>
        </section>
      )}
    </MainLayout>
  );
}
