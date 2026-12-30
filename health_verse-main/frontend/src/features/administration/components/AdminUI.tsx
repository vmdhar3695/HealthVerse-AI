import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { Crosshair, Loader2, type LucideIcon, MapPin, Search, X } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import type { AdminCall } from '../types';

export function StatusBadge({ status }: { status?: string }) {
  const normalized = (status || 'unknown').toLowerCase();
  let tone = 'slate';
  if (['approved', 'active', 'verified', 'available', 'operational', 'completed', 'sent'].includes(normalized)) tone = 'emerald';
  else if (['pending', 'submitted', 'waiting', 'cleaning', 'pending_patient_consent', 'logged_no_smtp'].includes(normalized)) tone = 'amber';
  else if (['booked', 'checked_in', 'called', 'in_consultation', 'in_use', 'urgent'].includes(normalized)) tone = 'blue';
  else if (['emergency', 'rejected', 'suspended', 'cancelled', 'failed', 'offline', 'no_show'].includes(normalized)) tone = 'rose';
  else if (['maintenance', 'on_leave', 'leave', 'skipped'].includes(normalized)) tone = 'violet';

  const label = normalized.replace(/_/g, ' ');
  return (
    <span className={`hv-badge hv-badge-${tone}`}>
      <span className="hv-badge-dot" />
      {label}
    </span>
  );
}

export function KpiCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = 'blue',
  spark,
}: {
  label: string;
  value: string | number;
  hint?: string;
  icon: LucideIcon;
  tone?: 'blue' | 'teal' | 'amber' | 'rose' | 'indigo';
  spark?: number[];
}) {
  const points = spark && spark.length > 1 ? spark : [3, 5, 4, 7, 6, 8, 9];
  const max = Math.max(...points, 1);
  const path = points
    .map((v, i) => `${i === 0 ? 'M' : 'L'} ${(i / (points.length - 1)) * 84} ${28 - (v / max) * 22}`)
    .join(' ');

  return (
    <article className={`hv-kpi-card hv-kpi-${tone}`}>
      <div className="hv-kpi-head">
        <div>
          <span className="hv-kpi-label">{label}</span>
          <strong className="hv-kpi-value">{value}</strong>
        </div>
        <div className={`hv-kpi-icon hv-icon-${tone}`}>
          <Icon size={20} />
        </div>
      </div>
      <div className="hv-kpi-foot">
        <span className="hv-kpi-hint">{hint || 'Real-time operational metric'}</span>
        <svg viewBox="0 0 84 30" className="hv-sparkline" aria-hidden="true">
          <path d={path} fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
    </article>
  );
}

export function LoadingSection({
  label = 'Loading live hospital data...',
  variant = 'table',
}: {
  label?: string;
  variant?: 'dashboard' | 'table' | 'grid';
}) {
  return (
    <div className="hv-loading-wrap" role="status" aria-live="polite">
      <div className="hv-inline-spinner">
        <Loader2 size={15} className="hv-spin" />
        <span>{label}</span>
      </div>
      {variant === 'dashboard' && (
        <div className="hv-kpi-grid">
          {[1, 2, 3, 4].map((k) => (
            <div key={k} className="hv-skeleton-card">
              <span className="hv-skeleton hv-skeleton-bar" style={{ width: '55%' }} />
              <span className="hv-skeleton hv-skeleton-title" />
              <span className="hv-skeleton hv-skeleton-bar" style={{ width: '80%' }} />
            </div>
          ))}
        </div>
      )}
      {variant === 'grid' && (
        <div className="hv-bed-grid">
          {[1, 2, 3, 4, 5, 6].map((k) => (
            <div key={k} className="hv-skeleton-card">
              <span className="hv-skeleton hv-skeleton-bar" style={{ width: '65%' }} />
              <span className="hv-skeleton hv-skeleton-bar" style={{ width: '40%' }} />
            </div>
          ))}
        </div>
      )}
      <div className="hv-skeleton-card">
        <span className="hv-skeleton hv-skeleton-title" />
        <span className="hv-skeleton hv-skeleton-bar" />
        <span className="hv-skeleton hv-skeleton-bar" style={{ width: '92%' }} />
        <span className="hv-skeleton hv-skeleton-bar" style={{ width: '78%' }} />
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  actionLabel,
  onAction,
}: {
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <div className="hv-empty-state">
      <div className="hv-empty-orb" />
      <h4>{title}</h4>
      <p>{description}</p>
      {actionLabel && onAction && (
        <button type="button" className="hv-btn hv-btn-primary" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  );
}

export function ModalDrawer({
  open,
  title,
  subtitle,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="hv-modal-backdrop" role="dialog" aria-modal="true" aria-label={title}>
      <div className="hv-modal-panel">
        <header className="hv-modal-head">
          <div>
            <h3>{title}</h3>
            {subtitle && <p>{subtitle}</p>}
          </div>
          <button type="button" className="hv-icon-btn" onClick={onClose} aria-label="Close modal">
            <X size={18} />
          </button>
        </header>
        <div className="hv-modal-body">{children}</div>
      </div>
    </div>
  );
}

interface GeoCandidate {
  display_name: string;
  latitude: number;
  longitude: number;
  city: string;
  state: string;
  pincode: string;
}

export function LocationPickerMap({
  latitude,
  longitude,
  call,
  onSelect,
}: {
  latitude: number;
  longitude: number;
  call: AdminCall;
  onSelect: (coords: { latitude: number; longitude: number; address?: string; city?: string; state?: string; pincode?: string }) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const markerRef = useRef<L.CircleMarker | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const [searchText, setSearchText] = useState('');
  const [candidates, setCandidates] = useState<GeoCandidate[]>([]);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    if (!containerRef.current) return;
    const map = L.map(containerRef.current, { scrollWheelZoom: false }).setView([latitude || 16.3067, longitude || 80.4365], 12);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap',
    }).addTo(map);
    const marker = L.circleMarker([latitude || 16.3067, longitude || 80.4365], {
      radius: 9,
      color: '#0d9488',
      fillColor: '#2563eb',
      fillOpacity: 0.9,
      weight: 2.5,
    }).addTo(map);

    map.on('click', async (ev: L.LeafletMouseEvent) => {
      const lat = Number(ev.latlng.lat.toFixed(6));
      const lon = Number(ev.latlng.lng.toFixed(6));
      marker.setLatLng([lat, lon]);
      onSelect({ latitude: lat, longitude: lon });
      const rev = await call<GeoCandidate>(`/admin/maps/reverse?lat=${lat}&lon=${lon}`);
      if (rev) {
        onSelect({
          latitude: lat,
          longitude: lon,
          address: rev.display_name,
          city: rev.city,
          state: rev.state,
          pincode: rev.pincode,
        });
      }
    });

    const timer = window.setTimeout(() => map.invalidateSize(), 120);
    mapRef.current = map;
    markerRef.current = marker;
    return () => {
      window.clearTimeout(timer);
      map.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (markerRef.current && mapRef.current) {
      markerRef.current.setLatLng([latitude, longitude]);
      mapRef.current.setView([latitude, longitude], 13);
      mapRef.current.invalidateSize();
    }
  }, [latitude, longitude]);

  async function applyCandidate(c: GeoCandidate) {
    onSelect({
      latitude: c.latitude,
      longitude: c.longitude,
      address: c.display_name,
      city: c.city,
      state: c.state,
      pincode: c.pincode,
    });
    setCandidates([]);
  }

  async function runGeocode() {
    const raw = searchText.trim();
    if (raw.length < 2) return;
    setSearching(true);
    // Immediate coordinate pair handling ("19.1136, 72.8697")
    const match = raw.match(/^\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*$/);
    if (match) {
      const lat = Number(match[1]);
      const lon = Number(match[2]);
      if (lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180) {
        onSelect({ latitude: lat, longitude: lon });
        const rev = await call<GeoCandidate>(`/admin/maps/reverse?lat=${lat}&lon=${lon}`);
        if (rev) await applyCandidate({ ...rev, latitude: lat, longitude: lon });
        setSearching(false);
        return;
      }
    }
    const rows = await call<GeoCandidate[]>(`/admin/maps/geocode?q=${encodeURIComponent(raw)}&limit=5`);
    setCandidates(rows || []);
    setSearching(false);
  }

  function useCurrentGps() {
    if (!navigator.geolocation) return;
    setSearching(true);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const lat = Number(pos.coords.latitude.toFixed(6));
        const lon = Number(pos.coords.longitude.toFixed(6));
        onSelect({ latitude: lat, longitude: lon });
        const rev = await call<GeoCandidate>(`/admin/maps/reverse?lat=${lat}&lon=${lon}`);
        if (rev) await applyCandidate({ ...rev, latitude: lat, longitude: lon });
        setSearching(false);
      },
      () => setSearching(false),
      { timeout: 6000 },
    );
  }

  return (
    <div className="hv-map-picker">
      <div className="hv-map-search-row">
        <div className="hv-input-icon">
          <Search size={15} />
          <input
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            placeholder="Search address, city, or coordinates (e.g. 19.1136, 72.8697)..."
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                void runGeocode();
              }
            }}
          />
        </div>
        <button type="button" className="hv-btn hv-btn-secondary" disabled={searching} onClick={runGeocode}>
          {searching ? 'Finding...' : 'Locate'}
        </button>
        <button type="button" className="hv-btn hv-btn-secondary" disabled={searching} onClick={useCurrentGps} title="Use browser GPS location">
          <Crosshair size={14} /> GPS
        </button>
      </div>
      {candidates.length > 0 && (
        <ul className="hv-geo-results">
          {candidates.map((c, idx) => (
            <li key={idx}>
              <button type="button" onClick={() => void applyCandidate(c)}>
                <MapPin size={14} />
                <span>{c.display_name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <div ref={containerRef} className="hv-leaflet-box" />
      <small className="hv-muted">Click anywhere on the OpenStreetMap canvas or search coordinates to pinpoint ({latitude.toFixed(4)}, {longitude.toFixed(4)}).</small>
    </div>
  );
}
