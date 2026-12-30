import { useState, type FormEvent } from 'react';
import { ArrowLeft, ArrowRight, Building2, Check } from 'lucide-react';
import type { RequestOptions } from '../../api/client';

export type Partner = {
  id: string; name: string; city: string; directory_id: string; address?: string; hospital_type?: string;
  departments?: string[]; facilities?: string[]; latitude?: number | null; longitude?: number | null;
};

type Call = <T>(path: string, options?: RequestOptions) => Promise<T | null>;
const blank = { name: '', city: '', hospital_type: 'other', address: '', directory_id: '', latitude: '', longitude: '', departments: '', facilities: '' };
const steps = ['Basic information', 'Location', 'Services', 'Review'];

export default function PartnerWizard({ call, onAdded }: { call: Call; onAdded: (hospital: Partner) => void }) {
  const [draft, setDraft] = useState(blank);
  const [step, setStep] = useState(0);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');
  const changes = (key: keyof typeof blank) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
    setDraft((data) => ({ ...data, [key]: event.target.value }));
    setNotice('');
  };
  const values = (field: string) => [...new Set(field.split(',').map((item) => item.trim()).filter(Boolean))];
  const hasLocation = Boolean(draft.latitude.trim() && draft.longitude.trim());
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (step === 1 && Boolean(draft.latitude) !== Boolean(draft.longitude)) {
      setNotice('Enter both coordinates or leave both blank.');
      return;
    }
    if (step === 2 && [values(draft.departments), values(draft.facilities)].some((items) => items.length > 30 || items.some((item) => item.length > 100))) {
      setNotice('Use up to 30 entries in each field, with at most 100 characters per entry.');
      return;
    }
    if (step < steps.length - 1) { setStep(step + 1); return; }
    setSaving(true);
    try {
      const result = await call<Partner>('/care/partners', { method: 'POST', body: {
        ...draft, name: draft.name.trim(), city: draft.city.trim(),
        latitude: hasLocation ? Number(draft.latitude) : null, longitude: hasLocation ? Number(draft.longitude) : null,
        departments: values(draft.departments), facilities: values(draft.facilities),
      } });
      if (result) { onAdded(result); setStep(0); setDraft(blank); setNotice('Partner hospital added.'); }
    } finally { setSaving(false); }
  }
  return <section className="partner-wizard">
    <h2><Building2 size={21} /> Add a partner hospital</h2>
    <ol aria-label="Hospital registration steps">{steps.map((label, index) => <li key={label} aria-current={step === index ? 'step' : undefined}>{index < step && <Check size={14} />}{label}</li>)}</ol>
    <form onSubmit={(event) => void submit(event)}>
      <fieldset><legend>{steps[step]}</legend>
        {step === 0 && <>
          <label>Hospital name<input value={draft.name} required minLength={2} maxLength={120} onChange={changes('name')} /></label>
          <label>Hospital type<select value={draft.hospital_type} onChange={changes('hospital_type')}><option value="other">Other</option><option value="government">Government</option><option value="private">Private</option><option value="charitable">Charitable</option></select></label>
        </>}
        {step === 1 && <>
          <label>City or district<input value={draft.city} required minLength={2} maxLength={120} onChange={changes('city')} /></label>
          <label>Street address<input value={draft.address} maxLength={400} onChange={changes('address')} /></label>
          <label>Latitude<input type="number" step="any" min={-90} max={90} value={draft.latitude} onChange={changes('latitude')} /></label>
          <label>Longitude<input type="number" step="any" min={-180} max={180} value={draft.longitude} onChange={changes('longitude')} /></label>
          <label>Directory source ID<input value={draft.directory_id} maxLength={150} onChange={changes('directory_id')} /></label>
          {hasLocation && <a href={'https://www.google.com/maps/search/?' + new URLSearchParams({ api: '1', query: draft.latitude + ',' + draft.longitude })} target="_blank" rel="noreferrer">Verify location on Google Maps</a>}
        </>}
        {step === 2 && <>
          <label>Departments<textarea value={draft.departments} onChange={changes('departments')} placeholder="General Medicine, Pediatrics" /></label>
          <label>Facilities<textarea value={draft.facilities} onChange={changes('facilities')} placeholder="Pharmacy, Laboratory" /></label>
          <p className="muted">Separate each entry with a comma.</p>
        </>}
        {step === 3 && <div className="wizard-review"><strong>{draft.name}</strong><p>{[draft.city, draft.address].filter(Boolean).join(' · ')}</p><p>{[...values(draft.departments), ...values(draft.facilities)].join(' · ')}</p></div>}
      </fieldset>
      <div className="wizard-actions">
        {step > 0 && <button type="button" className="subtle" disabled={saving} onClick={() => { setStep(step - 1); setNotice(''); }}><ArrowLeft size={16} /> Back</button>}
        <button disabled={saving}>{step < steps.length - 1 ? <>Continue <ArrowRight size={16} /></> : 'Add hospital'}</button>
      </div>
      {notice && <p role="status">{notice}</p>}
    </form>
  </section>;
}
