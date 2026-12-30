import { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import type { FacilityItem } from '../../types';

export default function FacilityMap({ facilities }: { facilities: FacilityItem[] }) {
  const container = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!container.current || !facilities.length) return;
    const map = L.map(container.current, { scrollWheelZoom: false });
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' }).addTo(map);
    const points = L.featureGroup().addTo(map);
    for (const facility of facilities) {
      if (!facility.location) continue;
      const [longitude, latitude] = facility.location.coordinates;
      const label = document.createElement('span');
      label.textContent = facility.properties?.name || 'Unnamed facility';
      L.circleMarker([latitude, longitude], { radius: 8, color: '#087d74', fillOpacity: 0.85 }).bindPopup(label).addTo(points);
    }
    const bounds = points.getBounds();
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [26, 26], maxZoom: 15 });
    else map.setView([20.6, 78.9], 5);
    return () => { map.remove(); };
  }, [facilities]);
  return <div className="facility-map" ref={container} aria-label="Map of matching healthcare facilities" />;
}
