import { useEffect } from 'react';
import { ArrowLeft, HeartPulse } from 'lucide-react';
import RuralPanel from '../features/rural-health/RuralPanel';
import type { RequestOptions } from '../api/client';

export default function PublicCare({ busy, error, call }: {
  busy: boolean; error: string; call: <T>(path: string, opts?: RequestOptions) => Promise<T | null>;
}) {
  useEffect(() => {
    if (location.hash === '#schemes') document.getElementById('schemes')?.scrollIntoView();
  }, []);
  return <div className="landing">
    <nav className="landing-nav" aria-label="Main navigation">
      <a className="brand" href="/"><HeartPulse size={24} /> HealthVerse <b>AI</b></a>
      <div className="landing-nav-actions"><a className="btn-outline" href="/"><ArrowLeft size={15} /> Home</a><a className="btn-primary" href="/login">Sign in</a></div>
    </nav>
    <main className="public-care">
      <h1>Find healthcare near you</h1>
      <p className="muted">Explore directory facilities, participating hospitals and government health schemes.</p>
      {error && <p role="status" className="error">{error}</p>}
      <RuralPanel busy={busy} call={call} onResult={() => undefined} />
    </main>
  </div>;
}
