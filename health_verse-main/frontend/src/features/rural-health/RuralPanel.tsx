import React, { useState } from 'react';
import { DEFAULT_LAT, DEFAULT_LON } from '../../api/client';
import FacilityMap from './FacilityMap';
import type { FacilityItem } from '../../types';

const CATEGORIES = ['hospital', 'health_center', 'clinic', 'pharmacy', 'diagnostic_center', 'blood_bank', 'doctors', 'all'];

interface Props {
  busy: boolean;
  call: <T = unknown>(path: string, opts?: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown }) => Promise<T | null>;
  onResult: (data: unknown) => void;
}

export default function RuralPanel({ busy, call }: Props) {
  const [lat, setLat] = useState(DEFAULT_LAT);
  const [lon, setLon] = useState(DEFAULT_LON);
  const [cat, setCat] = useState('hospital');
  const [namedOnly, setNamedOnly] = useState(false);
  const [matches, setMatches] = useState<Array<{ scheme_name?: string; name?: string; source_url?: string; url?: string; official_website?: string; advisory?: string }> | null>(null);
  const [partners, setPartners] = useState<Record<string, string>>({});
  const [locationMessage, setLocationMessage] = useState('');
  const [searched, setSearched] = useState(false);
  const [selected, setSelected] = useState(0);
  const [facilities, setFacilities] = useState<FacilityItem[]>([]);

  const locations = facilities.filter((facility) => facility.location);
  const place = locations[selected];
  const coordinate = place?.location?.coordinates;
  const mapsKey = import.meta.env.VITE_GOOGLE_MAPS_API_KEY?.trim();
  const destination = coordinate ? coordinate[1] + ',' + coordinate[0] : '';
  const mapsEmbed = mapsKey && destination
    ? 'https://www.google.com/maps/embed/v1/place?' + new URLSearchParams({ key: mapsKey, q: destination, zoom: '15' })
    : '';

  const [schemeAge, setSchemeAge] = useState(35);
  const [schemeGender, setSchemeGender] = useState<'F' | 'M'>('F');
  const [schemeState, setSchemeState] = useState('Andhra Pradesh');
  const [schemePregnant, setSchemePregnant] = useState(false);
  const [schemeBpl, setSchemeBpl] = useState(false);

  return (
    <>
      <section>
        <h2>Find a nearby facility</h2>
        <div className="form-row">
          <label>Latitude<input value={lat} onChange={(e) => setLat(e.target.value)} /></label>
          <label>Longitude<input value={lon} onChange={(e) => setLon(e.target.value)} /></label>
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
            if (list) { setFacilities(list); setSelected(0); setSearched(true); }
            const hospitals = await call<Array<{ id: string; directory_id: string }>>('/care/partners');
            if (hospitals) setPartners(Object.fromEntries(hospitals.filter((item) => item.directory_id).map((item) => [item.directory_id, item.id])));
          }}
        >
          Search facilities
        </button>
        <button className="subtle" onClick={() => {
          if (!navigator.geolocation) { setLocationMessage('Location is unavailable on this device.'); return; }
          navigator.geolocation.getCurrentPosition(({ coords }) => {
            setLat(coords.latitude.toFixed(5)); setLon(coords.longitude.toFixed(5)); setLocationMessage('Location set. Select Search facilities to continue.');
          }, () => setLocationMessage('You can enter latitude and longitude manually.'));
        }}>Use my location</button>
        {locationMessage && <p role="status">{locationMessage}</p>}
        {searched && !facilities.length && <p className="muted">No matching facilities were found.</p>}
        {places()}
        {facilities.length > 0 && <div className="facility-results">{facilities.map((facility, index) => {
          const name = facility.properties?.name || 'Unnamed facility';
          const location = facility.location?.coordinates;
          const partner = facility.source_id && partners[facility.source_id];
          const directions = location && 'https://www.google.com/maps/dir/?' + new URLSearchParams({ api: '1', destination: location[1] + ',' + location[0] });
          return <article key={facility.source_id || index}>
            <strong>{name}</strong>
            {typeof facility.distance_km === 'number' && <p>{facility.distance_km} km away (straight-line distance)</p>}
            {facility.properties?.source_state_ut && <p>{facility.properties.source_state_ut}</p>}
            {directions && <a className="btn-outline" href={directions} target="_blank" rel="noreferrer">Directions in Google Maps</a>}
            {partner && <p><a className="btn-primary" href={'/workspace?hospital=' + encodeURIComponent(partner)}>Book at this partner</a></p>}
          </article>;
        })}</div>}
      </section>

      <section id="schemes">
        <h2>Government health schemes</h2>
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
          onClick={async () => {
            const result = await call<{ matched_schemes: NonNullable<typeof matches> }>('/schemes/match', {
              method: 'POST', body: { age: schemeAge, gender: schemeGender, state: schemeState, pregnant: schemePregnant, bpl_or_eligible_family: schemeBpl },
            });
            if (result) setMatches(result.matched_schemes);
          }}
        >
          Find possible matches
        </button>
        {matches && (matches.length ? <ul>{matches.map((scheme, index) => {
          const published = scheme.official_website || scheme.source_url || scheme.url;
          const title = scheme.scheme_name || scheme.name || 'Health scheme';
          return <li key={index}>{published?.startsWith('https://') ? <a href={published} target="_blank" rel="noreferrer">{title}</a> : title} <small>{scheme.advisory}</small></li>;
        })}</ul> : <p className="muted">No matches for this profile.</p>)}
      </section>

    </>
  );

  function places() {
    if (!locations.length) return null;
    if (!mapsEmbed) return <FacilityMap facilities={locations} />;
    return <div className="facility-map-controls">
      <label>Location on Google Maps<select value={selected} onChange={(event) => setSelected(Number(event.target.value))}>
        {locations.map((facility, index) => <option key={facility.source_id || index} value={index}>{index + 1}. {facility.properties?.name || 'Unnamed facility'}</option>)}
      </select></label>
      <iframe className="facility-map-frame" title={'Google Maps location for ' + (place?.properties?.name || 'selected facility')}
        src={mapsEmbed} loading="lazy" referrerPolicy="strict-origin-when-cross-origin" allowFullScreen />
    </div>;
  }

}
