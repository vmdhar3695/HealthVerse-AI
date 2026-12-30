import React, { useState } from 'react';
import { DEFAULT_LAT, DEFAULT_LON } from '../../api/client';
import type { FacilityItem } from '../../types';

const CATEGORIES = ['hospital', 'health_center', 'clinic', 'pharmacy', 'diagnostic_center', 'blood_bank', 'doctors', 'all'];

interface Props {
  busy: boolean;
  call: <T = unknown>(path: string, opts?: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown }) => Promise<T | null>;
  onResult: (data: unknown) => void;
}

export default function RuralPanel({ busy, call, onResult }: Props) {
  const [lat, setLat] = useState(DEFAULT_LAT);
  const [lon, setLon] = useState(DEFAULT_LON);
  const [cat, setCat] = useState('hospital');
  const [namedOnly, setNamedOnly] = useState(false);
  const [facilities, setFacilities] = useState<FacilityItem[]>([]);

  const [schemeAge, setSchemeAge] = useState(35);
  const [schemeGender, setSchemeGender] = useState<'F' | 'M'>('F');
  const [schemeState, setSchemeState] = useState('Andhra Pradesh');
  const [schemePregnant, setSchemePregnant] = useState(false);
  const [schemeBpl, setSchemeBpl] = useState(true);

  return (
    <>
      <section>
        <h2>Nearby Healthcare Facilities (S = 0.5D + 0.3C + 0.2V)</h2>
        <div className="form-row">
          <label>Lat<input value={lat} onChange={(e) => setLat(e.target.value)} /></label>
          <label>Lon<input value={lon} onChange={(e) => setLon(e.target.value)} /></label>
          <label>
            Category
            <select value={cat} onChange={(e) => setCat(e.target.value)}>
              {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          <label><input type="checkbox" checked={namedOnly} onChange={(e) => setNamedOnly(e.target.checked)} /> Named only</label>
        </div>
        <button
          disabled={busy}
          onClick={async () => {
            const list = await call<FacilityItem[]>(
              `/facilities?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}&category=${encodeURIComponent(cat)}&named_only=${namedOnly}`
            );
            if (list) setFacilities(list);
          }}
        >
          Find &amp; Rank Facilities
        </button>
      </section>

      <section>
        <h2>Rule-Based Government Scheme Matcher</h2>
        <div className="form-row">
          <label>Age<input type="number" value={schemeAge} onChange={(e) => setSchemeAge(+e.target.value)} /></label>
          <label>
            Gender
            <select value={schemeGender} onChange={(e) => setSchemeGender(e.target.value as 'F' | 'M')}>
              <option value="F">Female</option>
              <option value="M">Male</option>
            </select>
          </label>
          <label>State<input value={schemeState} onChange={(e) => setSchemeState(e.target.value)} /></label>
          <label><input type="checkbox" checked={schemePregnant} onChange={(e) => setSchemePregnant(e.target.checked)} /> Pregnant</label>
          <label><input type="checkbox" checked={schemeBpl} onChange={(e) => setSchemeBpl(e.target.checked)} /> Eligible Family/BPL</label>
        </div>
        <button
          disabled={busy}
          onClick={async () =>
            onResult(
              await call('/schemes/match', {
                method: 'POST',
                body: {
                  age: schemeAge,
                  gender: schemeGender,
                  state: schemeState,
                  pregnant: schemePregnant,
                  bpl_or_eligible_family: schemeBpl,
                },
              })
            )
          }
        >
          Check Eligible Schemes
        </button>
      </section>

      {facilities.map((r, i) => (
        <article key={i}>
          <b>{r.properties?.name || 'Unnamed facility'}</b>
          <p>
            {r.distance_km} km straight-line (~{r.estimated_road_km} km road est.) · Score {r.ranking_score} · {r.properties?.cleaned_category}
          </p>
          {r.location && (
            <a
              target="_blank"
              rel="noreferrer"
              href={`https://www.openstreetmap.org/?mlat=${r.location.coordinates[1]}&mlon=${r.location.coordinates[0]}#map=16/${r.location.coordinates[1]}/${r.location.coordinates[0]}`}
            >
              OpenStreetMap Navigation ↗
            </a>
          )}
        </article>
      ))}
    </>
  );
}
