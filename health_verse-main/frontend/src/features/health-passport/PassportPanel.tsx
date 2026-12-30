import { useEffect, useState } from 'react';
import type { DocumentItem } from '../../types';
import { API_BASE, type RequestOptions } from '../../api/client';
import { firebaseAuth } from '../../api/firebase';

type Summary = { summary_en?: string; summary_te?: string };
type Answer = { answer: string; abstained: boolean };
type Timeline = Record<string, Array<{ DESCRIPTION?: string; CODE?: string; VALUE?: string | number; UNITS?: string; DATE?: string; START?: string; DATE_KIND?: string }>>;

export default function PassportPanel({ pid, busy, canVerify = false, call, onResult }: {
  pid: string; busy: boolean; canVerify?: boolean; call: <T>(path: string, opts?: RequestOptions) => Promise<T | null>; onResult: (data: unknown) => void;
}) {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [message, setMessage] = useState('');
  const path = encodeURIComponent(pid);

  async function refreshDocs() {
    const list = await call<DocumentItem[]>('/documents/' + path);
    if (list) setDocs(list);
  }

  useEffect(() => { if (pid) void refreshDocs(); }, [pid, call]);

  return <>
    <section><h2>Medical reports</h2><p className="muted">Review recorded measurements and extracted values alongside their source pages.</p>
      {!canVerify && <form className="care-form" onSubmit={async (event) => {
        event.preventDefault();
        if (!file) return;
        if (file.size > 10_000_000) { setMessage('Choose a PDF smaller than 10 MB.'); return; }
        const form = event.currentTarget;
        const payload = new FormData();
        payload.append('file', file);
        const saved = await call('/documents/' + path, { method: 'POST', body: payload, form: true });
        if (saved) { form.reset(); setFile(null); setMessage('Report added. Extracted measurements are awaiting review.'); await refreshDocs(); }
      }}>
        <label>Text-based PDF <input type="file" accept="application/pdf" onChange={(event) => setFile(event.target.files?.[0] || null)} /></label>
        <button disabled={!file || !pid || busy}>Upload report</button>
      </form>}
      {message && <p role="status" className="success-note">{message}</p>}
      {!docs.length && <p className="muted">No reports to show yet.</p>}
      {docs.map((doc) => <article className="report-card" key={doc.id}>
        <div className="section-heading"><strong>{doc.name}</strong><span className="visit-status">{doc.labs_verified ? 'Clinician reviewed' : 'Awaiting review'}</span></div>
        {Boolean(doc.extracted_labs?.length) && <details><summary>Measurements from this report</summary>
          <ul>{doc.extracted_labs?.map((lab, index) => <li key={index}>{lab.label} · {lab.value} {lab.unit} · page {lab.page}</li>)}</ul>
        </details>}
        <button className="subtle" disabled={busy} onClick={async () => {
          try {
            const token = await firebaseAuth?.currentUser?.getIdToken();
            if (!token) throw new Error();
            const response = await fetch(API_BASE + '/documents/' + doc.id + '/original', { headers: { Authorization: 'Bearer ' + token } });
            if (!response.ok) throw new Error();
            const url = URL.createObjectURL(await response.blob());
            const link = document.createElement('a');
            link.href = url;
            link.download = doc.name;
            link.click();
            setTimeout(() => URL.revokeObjectURL(url), 10000);
          } catch { setMessage('The original report is unavailable.'); }
        }}>Download original</button>
        <button className="subtle" disabled={busy} onClick={async () => {
          setSummary(await call<Summary>('/documents/' + doc.id + '/summarize?language=both', { method: 'POST' }));
        }}>View summary</button>
        {canVerify && !doc.labs_verified && Boolean(doc.extracted_labs?.length) && <button disabled={busy} onClick={async () => {
          if (!window.confirm('Confirm you checked the extracted values against the original report.')) return;
          if (await call('/documents/' + doc.id + '/verify', { method: 'PATCH', body: { verified: true } })) await refreshDocs();
        }}>Mark measurements verified</button>}
      </article>)}
      {summary && <div className="bilingual-grid"><article className="risk-card"><strong>English</strong><pre>{summary.summary_en}</pre></article><article className="risk-card" lang="te"><strong>తెలుగు</strong><pre>{summary.summary_te}</pre></article></div>}
    </section>
    {!canVerify && <section><h2>Ask about your reports</h2><p className="muted">Find excerpts that mention a measurement or topic in your uploaded records.</p>
      <form className="care-form" onSubmit={async (event) => {
        event.preventDefault();
        setAnswer(await call<Answer>('/rag/' + path, { method: 'POST', body: { question } }));
      }}>
        <label>Question<input value={question} required maxLength={500} placeholder="What does my report say about HbA1c?" onChange={(event) => setQuestion(event.target.value)} /></label>
        <button disabled={!question.trim() || !pid || busy || !docs.length}>Find in reports</button>
      </form>
      {answer && <div className="report-card"><strong>{answer.abstained ? 'Evidence unavailable' : 'From your reports'}</strong><pre>{answer.answer}</pre></div>}
    </section>}
    <section><h2>Health timeline</h2>
      <button disabled={!pid || busy} onClick={async () => setTimeline(await call<Timeline>('/passport/' + path))}>Load timeline</button>
      {!canVerify && <button disabled={!pid || busy} className="subtle" onClick={async () => onResult(await call('/passport/' + path + '/fhir'))}>Prepare record export</button>}
      {timeline && (Object.values(timeline).some((items) => items.length)
        ? Object.entries(timeline).map(([key, items]) => items.length > 0 && <div key={key}><h3>{key.replaceAll('_', ' ')}</h3><ul>{items.map((item, index) => <li key={index}>{item.DESCRIPTION || item.CODE || 'Record'} {item.VALUE} {item.UNITS} · {item.DATE_KIND === 'uploaded' ? 'Report added ' : ''}{(item.DATE || item.START || '').slice(0, 10)}</li>)}</ul></div>)
        : <p className="muted">No timeline entries yet.</p>)}
    </section>
  </>;
}
