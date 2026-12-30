import React from 'react';
import { REDOC_URL, SWAGGER_URL } from '../api/client';
import type { AuthSession, HealthStatus, UserRole } from '../types';

export interface TabItem {
  id: string;
  en: string;
  te: string;
}

interface Props {
  tabs: TabItem[];
  activeTab: string;
  onSelectTab: (id: string) => void;
  lang: 'en' | 'te';
  onToggleLang: () => void;
  largeText: boolean;
  onToggleLargeText: () => void;
  health: HealthStatus | null;
  auth: AuthSession | null;
  onSwitchRole: (role: UserRole) => void;
  children: React.ReactNode;
}

export default function MainLayout({
  tabs,
  activeTab,
  onSelectTab,
  lang,
  onToggleLang,
  largeText,
  onToggleLargeText,
  health,
  auth,
  onSwitchRole,
  children,
}: Props) {
  const currentTab = tabs.find((t) => t.id === activeTab);

  return (
    <div className={`layout ${largeText ? 'large-text' : ''}`}>
      <aside>
        <h2>
          HealthVerse<span> AI</span>
        </h2>
        <small>MODULAR ECOSYSTEM</small>
        {tabs.map((t) => (
          <button type="button" className={activeTab === t.id ? 'active' : ''} key={t.id} onClick={() => onSelectTab(t.id)}>
            {lang === 'te' ? t.te : t.en}
          </button>
        ))}

        <div className="sidebar-links">
          <small>API &amp; ACCESSIBILITY</small>
          <a className="nav-link" href={SWAGGER_URL} target="_blank" rel="noreferrer">
            Swagger UI (/docs) ↗
          </a>
          <a className="nav-link" href={REDOC_URL} target="_blank" rel="noreferrer">
            ReDoc (/redoc) ↗
          </a>
          <button type="button" className="mini-btn" onClick={onToggleLang}>
            Language: {lang === 'en' ? 'English -> తెలుగు' : 'తెలుగు -> English'}
          </button>
          <button type="button" className="mini-btn" onClick={onToggleLargeText}>
            {largeText ? 'Standard Text' : 'Elderly Large Text (A+)'}
          </button>
        </div>
      </aside>

      <main>
        <header>
          <div>
            <small>CSM-A05 / B.Tech Major Project</small>
            <h1>{(lang === 'te' ? currentTab?.te : currentTab?.en) || activeTab}</h1>
          </div>
          <div className="header-actions">
            <select aria-label="Active demo role" value={auth?.role || 'demo'} onChange={(e) => onSwitchRole(e.target.value as UserRole)}>
              <option value="demo">Role: Unauthenticated Demo</option>
              <option value="patient">Role: Patient (JWT)</option>
              <option value="doctor">Role: Doctor (Consent Required)</option>
              <option value="admin">Role: Hospital Admin</option>
            </select>
            <span className={`pill ${health?.status === 'ok' ? 'ok' : 'warn'}`}>
              {health?.status === 'ok' ? `Atlas: ${health.database} (${health.collections_count} cols)` : 'API Offline'}
            </span>
            <a className="btn-link" href={SWAGGER_URL} target="_blank" rel="noreferrer">
              Open Swagger Docs ↗
            </a>
          </div>
        </header>

        <p className="notice">
          {lang === 'te'
            ? 'ఇది పరిశోధన నమూనా మాత్రమే. వైద్య నిర్ధారణ లేదా మందుల కోసం ఉపయోగించవద్దు.'
            : 'Research decision-support prototype only. Does not perform autonomous diagnosis, prescribe medication, or replace doctors.'}
        </p>

        {children}
      </main>
    </div>
  );
}
