import React, { useState } from 'react';
import type { DocumentItem } from '../../types';

interface Props {
  pid: string;
  busy: boolean;
  call: <T = unknown>(path: string, opts?: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown; form?: boolean }) => Promise<T | null>;
  onResult: (data: unknown) => void;
}

export default function PassportPanel({ pid, busy, call, onResult }: Props) {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [question, setQuestion] = useState('');
  const [file, setFile] = useState<File | null>(null);

  return (
    <section>
      <h2>Digital Health Passport, Grounded RAG &amp; FHIR R4</h2>
      <button disabled={!pid || busy} onClick={async () => onResult(await call('/passport/' + pid))}>
        Load EHR Timeline
      </button>
      <button disabled={!pid || busy} onClick={async () => onResult(await call(`/passport/${pid}/fhir`))}>
        Export HL7 FHIR R4 Bundle
      </button>
      <button
        disabled={!pid || busy}
        onClick={async () => {
          const list = await call<DocumentItem[]>('/documents/' + pid);
          if (list) setDocs(list);
        }}
      >
        List Uploaded PDFs
      </button>
      <hr />
      <input type="file" accept="application/pdf" onChange={(e) => setFile(e.target.files?.[0] || null)} />
      <button
        disabled={!file || !pid || busy}
        onClick={async () => {
          if (!file) return;
          const f = new FormData();
          f.append('file', file);
          const r = await call('/documents/' + pid, { method: 'POST', body: f, form: true });
          if (r) {
            onResult(r);
            const list = await call<DocumentItem[]>('/documents/' + pid);
            if (list) setDocs(list);
          }
        }}
      >
        Upload &amp; Extract Labs
      </button>
      {docs.length > 0 && (
        <div className="doc-list">
          {docs.map((d) => (
            <article key={d.id}>
              <b>{d.name}</b> ({d.extracted_labs?.length || 0} extracted labs)
              <button
                disabled={busy}
                onClick={async () => onResult(await call(`/documents/${d.id}/summarize?language=both`, { method: 'POST' }))}
              >
                English + Telugu Summary
              </button>
            </article>
          ))}
        </div>
      )}
      <hr />
      <input value={question} placeholder="Ask grounded question on uploaded PDFs" onChange={(e) => setQuestion(e.target.value)} />
      <button disabled={!question || !pid || busy} onClick={async () => onResult(await call('/rag/' + pid, { method: 'POST', body: { question } }))}>
        Grounded Q&amp;A
      </button>
    </section>
  );
}
