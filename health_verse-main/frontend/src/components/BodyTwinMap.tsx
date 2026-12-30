import { Component, lazy, Suspense, useState, type ReactNode } from 'react';
import { Activity, HeartPulse, Wind, Droplet, Ruler } from 'lucide-react';
import BodyIllustration from './BodyIllustration';

const BodyScene = lazy(() => import('./BodyScene'));

class SceneFallback extends Component<{ children: ReactNode; fallback: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}

const systems = [
  { name: 'Heart & circulation', icon: HeartPulse, x: 104, y: 101, readings: [['Systolic pressure', 'sbp', 'mmHg'], ['Diastolic pressure', 'dbp', 'mmHg'], ['Heart rate', 'hr', 'bpm']] },
  { name: 'Metabolic health', icon: Activity, x: 112, y: 124, readings: [['Blood glucose', 'glucose', 'mg/dL'], ['HbA1c', 'hba1c', '%']] },
  { name: 'Kidney health', icon: Droplet, x: 89, y: 148, readings: [['Creatinine', 'creatinine', 'mg/dL']] },
  { name: 'Lungs & breathing', icon: Wind, x: 86, y: 86, readings: [['Oxygen saturation', 'spo2', '%']] },
  { name: 'Body measurements', icon: Ruler, x: 100, y: 200, readings: [['Weight', 'weight', 'kg'], ['Body mass index', 'bmi', 'kg/m²']] },
];

export default function BodyTwinMap({ state }: { state: Record<string, number | null> }) {
  const [active, setActive] = useState(0);
  const [threeDimensional, setThreeDimensional] = useState(false);
  const system = systems[active];
  return <div className="twin-map-wrap">
    <div className="svg-pane">
      {threeDimensional ? <SceneFallback fallback={<p>3D view unavailable on this device.</p>}>
        <Suspense fallback={<p role="status">Loading body model…</p>}><div className="body-scene"><BodyScene active={active} onSelect={setActive} /></div></Suspense>
      </SceneFallback> : <BodyIllustration>{systems.map((item, index) => <circle key={item.name} cx={item.x} cy={item.y} r={active === index ? 6 : 4} fill={active === index ? '#ffd3b3' : '#80ffdd'} stroke="#122c39" strokeWidth="1.5" onClick={() => setActive(index)} />)}</BodyIllustration>}
      <button className="subtle" aria-pressed={threeDimensional} onClick={() => setThreeDimensional(!threeDimensional)}>{threeDimensional ? 'View body map' : 'Explore in 3D'}</button>
    </div>
    <div className="twin-details">
      <nav className="system-list" aria-label="Body systems">
        {systems.map(({ name, icon: Icon }, index) => <button key={name} aria-pressed={index === active} className={'sys-item' + (index === active ? ' selected' : '')} onClick={() => setActive(index)}><Icon size={17} />{name}</button>)}
      </nav>
      <div className="reading-panel" aria-live="polite"><h3>{system.name}</h3><dl>{system.readings.map(([label, code, units]) =>
        <div key={code}><dt>{label}</dt><dd>{state[code] == null ? 'No reading recorded' : <>{state[code]} <small>{units}</small></>}</dd></div>)}</dl></div>
    </div>
  </div>;
}
