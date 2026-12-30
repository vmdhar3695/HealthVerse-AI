import { Activity, ArrowLeft, LogOut, Menu, X } from 'lucide-react';
import { useState, type ReactNode } from 'react';

export interface TabItem { id: string; en: string; te: string; }
interface Props {
  tabs: TabItem[]; activeTab: string; onSelectTab: (id: string) => void;
  lang: 'en' | 'te'; onToggleLang: () => void; largeText: boolean; onToggleLargeText: () => void;
  workspace: string; onLogout: () => unknown; children: ReactNode;
}
export default function MainLayout({ tabs, activeTab, onSelectTab, lang, onToggleLang, largeText, onToggleLargeText, workspace, onLogout, children }: Props) {
  const [open, setOpen] = useState(false);
  const current = tabs.find((tab) => tab.id === activeTab);
  return <div className={`layout ${largeText ? 'large-text' : ''}`}>
    <div className="mobile-bar"><a className="brand" href="/"><Activity size={20} /> HealthVerse AI</a><button aria-controls="workspace-navigation" aria-expanded={open} aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button></div>
    <aside id="workspace-navigation" className={open ? 'is-open' : ''}>
      <a className="sidebar-brand" href="/"><Activity size={21} /><strong>HealthVerse AI</strong></a>
      <small>{workspace}</small>
      <nav aria-label="Workspace navigation">
        {tabs.map((tab) => <button type="button" aria-current={activeTab === tab.id ? 'page' : undefined} className={activeTab === tab.id ? 'active' : ''} key={tab.id} onClick={() => { onSelectTab(tab.id); setOpen(false); }}>
          {lang === 'te' ? tab.te : tab.en}
        </button>)}
      </nav>
      <div className="sidebar-links">
        <button type="button" onClick={onToggleLang}>{lang === 'en' ? 'తెలుగు' : 'English'}</button>
        <button type="button" onClick={onToggleLargeText}>{largeText ? 'Standard text' : 'Larger text'}</button>
        <a className="nav-link" href="/"><ArrowLeft size={15} /> Home</a>
        <button type="button" onClick={onLogout}><LogOut size={15} /> Sign out</button>
      </div>
    </aside>
    <main><header><div><small>{workspace}</small><h1>{lang === 'te' ? current?.te : current?.en}</h1></div></header>{children}</main>
  </div>;
}
