import {
  Activity,
  Building2,
  CalendarCheck2,
  CalendarClock,
  FileText,
  HeartPulse,
  MapPin,
  Pill,
  Search,
  Sparkles,
  Stethoscope,
  Upload,
} from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import type { FacilityItem } from '../../../types';
import { EmptyState, LoadingSection, StatusBadge } from '../../administration/components/AdminUI';
import FacilityMap from '../../rural-health/FacilityMap';
import type {
  PatientAppointment,
  PatientCall,
  PatientDashboardData,
  PatientDoctor,
  PatientHospital,
} from '../types';

export function PatientDashboardView({
  call,
  onNavigate,
}: {
  call: PatientCall;
  onNavigate: (tab: string) => void;
}) {
  const [data, setData] = useState<PatientDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionMsg, setActionMsg] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    const res = await call<PatientDashboardData>('/patient/dashboard');
    if (res) setData(res);
    setLoading(false);
  }, [call]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading && !data) return <LoadingSection label="Loading your personal health dashboard..." />;
  if (!data) return <EmptyState title="Dashboard unavailable" description="Could not load your dashboard right now." />;

  const { profile, stats, upcoming_appointment: nextAppt, recent_reports: reports, health_overview: ov, ai_insights: insights } = data;

  const statCards = [
    { label: 'Total Medical Reports', value: stats.total_reports, icon: FileText, tab: 'records', sub: 'Uploaded & doctor-shared' },
    { label: 'Upcoming Appointments', value: stats.upcoming_appointments, icon: CalendarCheck2, tab: 'appointments', sub: 'Scheduled & confirmed' },
    { label: 'Active Prescriptions', value: stats.active_prescriptions, icon: Pill, tab: 'prescriptions', sub: 'Current medications' },
    { label: 'Medical Consultations', value: stats.consultations_count, icon: Stethoscope, tab: 'consultations', sub: 'Shared doctor notes' },
    { label: 'HealthTwin Status', value: `${stats.healthtwin_completeness_pct}%`, icon: HeartPulse, tab: 'healthtwin', sub: stats.healthtwin_ready ? 'Digital Twin ready' : 'Add readings to enrich' },
    { label: 'Follow-ups', value: stats.follow_ups_count, icon: CalendarClock, tab: 'follow-ups', sub: 'Recommended visits' },
  ];

  async function quickCancel(apptId: string) {
    const res = await call(`/patient/appointments/${encodeURIComponent(apptId)}/cancel`, { method: 'PATCH', body: { reason: 'Cancelled from dashboard' } });
    if (res) {
      setActionMsg('Appointment cancelled.');
      await load();
    }
  }

  return (
    <div className="hv-stack-md">
      <div className="hv-hero-banner" style={{ background: 'linear-gradient(125deg, #0f1f3d 0%, #10242c 60%, #0d9488 100%)' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
          {profile.photo_url ? (
            <img src={profile.photo_url} alt={profile.full_name} style={{ width: 54, height: 54, borderRadius: 999, objectFit: 'cover', border: '2px solid rgba(255,255,255,0.4)' }} />
          ) : (
            <div style={{ width: 54, height: 54, borderRadius: 999, background: 'rgba(255,255,255,0.18)', display: 'grid', placeItems: 'center', fontWeight: 700, fontSize: 20 }}>
              {(profile.full_name || 'P')[0].toUpperCase()}
            </div>
          )}
          <div>
            <span className="hv-hero-eyebrow">PATIENT ID: {profile.patient_code} &bull; {new Date().toLocaleDateString()}</span>
            <h2>Welcome back, {profile.full_name}!</h2>
            <p>Here is your connected health overview across reports, appointments, AI insights, and HealthTwin.</p>
          </div>
        </div>
        <div className="hv-hero-actions">
          <button type="button" className="hv-btn hv-btn-primary" onClick={() => onNavigate('records')}>
            <Upload size={15} /> Upload Report
          </button>
          <button type="button" className="hv-btn hv-btn-light" onClick={() => onNavigate('find-healthcare')}>
            <Building2 size={15} /> Book Visit
          </button>
        </div>
      </div>

      {actionMsg && <div className="hv-banner-ok">{actionMsg}</div>}

      <div className="hv-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(185px, 1fr))' }}>
        {statCards.map((c) => {
          const Icon = c.icon;
          return (
            <button
              key={c.label}
              type="button"
              onClick={() => onNavigate(c.tab)}
              className="hv-kpi-card"
              style={{ textAlign: 'left', cursor: 'pointer', border: '1px solid #e2e8f0' }}
            >
              <div className="hv-kpi-top">
                <span>{c.label}</span>
                <Icon size={17} />
              </div>
              <strong>{c.value}</strong>
              <small>{c.sub}</small>
            </button>
          );
        })}
      </div>

      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>Quick Actions</h3>
            <p>Jump straight to common tasks</p>
          </div>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
          <button type="button" className="hv-btn hv-btn-primary" onClick={() => onNavigate('records')}><Upload size={14} /> Upload Medical Report</button>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={() => onNavigate('find-healthcare')}><MapPin size={14} /> Find Hospital &amp; Doctor</button>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={() => onNavigate('appointments')}><CalendarCheck2 size={14} /> Manage Appointments</button>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={() => onNavigate('ai-assistant')}><Sparkles size={14} /> Ask AI About Reports</button>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={() => onNavigate('healthtwin')}><HeartPulse size={14} /> Open HealthTwin</button>
          <button type="button" className="hv-btn hv-btn-secondary" onClick={() => onNavigate('prescriptions')}><Pill size={14} /> View Prescriptions</button>
        </div>
      </article>

      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head">
            <div><h3>Upcoming Appointment</h3><p>Connected to Hospital &amp; Doctor portals</p></div>
            <button type="button" className="hv-btn hv-btn-ghost hv-btn-xs" onClick={() => onNavigate('appointments')}>View all</button>
          </div>
          {nextAppt ? (
            <div className="hv-stack-sm">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <strong>{nextAppt.doctor_name}</strong>
                <StatusBadge status={nextAppt.status} />
              </div>
              <p className="hv-muted">{nextAppt.hospital_name} &bull; {nextAppt.specialization || nextAppt.department}</p>
              <p style={{ fontSize: 13.5 }}>
                <strong>{new Date(nextAppt.scheduled_at).toLocaleString()}</strong> &bull; {nextAppt.appointment_type === 'online' ? 'Online Consultation' : 'In-person Visit'}
              </p>
              <div style={{ display: 'flex', gap: 8, marginTop: 6 }}>
                <button type="button" className="hv-btn hv-btn-secondary hv-btn-xs" onClick={() => onNavigate('appointments')}>View / Reschedule</button>
                {nextAppt.status !== 'cancelled' && (
                  <button type="button" className="hv-btn hv-btn-ghost hv-btn-xs" onClick={() => void quickCancel(nextAppt.id)}>Cancel</button>
                )}
              </div>
            </div>
          ) : (
            <EmptyState title="No upcoming appointments" description="Search nearby hospitals and book your next consultation." />
          )}
        </article>

        <article className="hv-card">
          <div className="hv-card-head">
            <div><h3>AI Health Insights</h3><p>Every observation includes its source and date</p></div>
            <button type="button" className="hv-btn hv-btn-ghost hv-btn-xs" onClick={() => onNavigate('ai-assistant')}>Open AI Chat</button>
          </div>
          {insights.length ? (
            <div className="hv-stack-sm">
              {insights.map((ins, idx) => (
                <div key={idx} style={{ padding: '10px 12px', background: '#f8fafc', borderRadius: 10, border: '1px solid #e2e8f0' }}>
                  <strong style={{ fontSize: 13.5 }}>{ins.title}</strong>
                  <p style={{ margin: '4px 0', fontSize: 13, color: '#475569' }}>{ins.detail}</p>
                  <small className="hv-muted">Source: {ins.source} &bull; Date: {ins.date || 'Recorded'}</small>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title="No insights yet" description="Upload a medical report or record a measurement to generate grounded insights." />
          )}
        </article>
      </div>

      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head">
            <div><h3>Recent Medical Reports</h3><p>Patient-uploaded &amp; doctor-shared documents</p></div>
            <button type="button" className="hv-btn hv-btn-ghost hv-btn-xs" onClick={() => onNavigate('records')}>Open Records</button>
          </div>
          {reports.length ? (
            <div className="hv-table-wrap">
              <table className="hv-table">
                <thead><tr><th>Report</th><th>Category</th><th>Uploaded By</th><th>Status</th></tr></thead>
                <tbody>
                  {reports.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <strong>{r.name}</strong>
                        <small className="hv-cell-sub">{strDate(r.report_date || r.uploaded_at)}</small>
                      </td>
                      <td>{r.category}</td>
                      <td>{r.uploaded_by_role === 'doctor' ? 'Doctor' : 'Patient'}</td>
                      <td><StatusBadge status={r.doctor_review_status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No reports uploaded yet" description="Upload a lab report or scan PDF/image to store it securely." />
          )}
        </article>

        <article className="hv-card">
          <div className="hv-card-head">
            <div><h3>Health Overview</h3><p>Measurements show their exact recorded date</p></div>
            <button type="button" className="hv-btn hv-btn-ghost hv-btn-xs" onClick={() => onNavigate('tracking')}>Log Reading</button>
          </div>
          <div className="hv-stack-sm">
            {ov.latest_measurements.length ? (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10 }}>
                {ov.latest_measurements.map((m) => (
                  <div key={m.code} style={{ padding: 10, borderRadius: 10, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                    <small className="hv-muted">{m.label}</small>
                    <div style={{ fontSize: 18, fontWeight: 700, color: '#0f172a' }}>{m.value} <span style={{ fontSize: 12, fontWeight: 500 }}>{m.unit}</span></div>
                    <small className="hv-muted">Date: {m.date}</small>
                  </div>
                ))}
              </div>
            ) : (
              <p className="hv-muted">No recent measurements recorded yet.</p>
            )}
            <div style={{ fontSize: 13 }}>
              <strong>Conditions:</strong> {ov.conditions.length ? ov.conditions.map((c) => c.DESCRIPTION).join(', ') : 'None recorded'}
            </div>
            <div style={{ fontSize: 13 }}>
              <strong>Allergies:</strong> {ov.allergies.length ? ov.allergies.join(', ') : 'None recorded'}
            </div>
            <div style={{ fontSize: 13 }}>
              <strong>Active Medications:</strong> {ov.active_medications.length ? ov.active_medications.map((m) => m.name).join(', ') : 'None active'}
            </div>
          </div>
        </article>
      </div>
    </div>
  );
}

function strDate(v?: string): string {
  return v ? String(v).slice(0, 10) : '';
}

export function PatientFindHealthcareAndBookingView({
  call,
  onBooked,
}: {
  call: PatientCall;
  onBooked: () => void;
}) {
  const [hospitals, setHospitals] = useState<PatientHospital[]>([]);
  const [doctors, setDoctors] = useState<PatientDoctor[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [city, setCity] = useState('');
  const [specialization, setSpecialization] = useState('');
  const [viewMode, setViewMode] = useState<'hospitals' | 'doctors'>('hospitals');
  const [showMap, setShowMap] = useState(true);
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [notice, setNotice] = useState('');

  // Booking Modal State
  const [bookingDoctor, setBookingDoctor] = useState<PatientDoctor | null>(null);
  const [bookDate, setBookDate] = useState(new Date().toISOString().slice(0, 10));
  const [slots, setSlots] = useState<Array<{ time: string; scheduled_at: string }>>([]);
  const [selectedSlot, setSelectedSlot] = useState('');
  const [apptType, setApptType] = useState<'in_person' | 'online'>('in_person');
  const [reason, setReason] = useState('');
  const [bookMsg, setBookMsg] = useState('');

  const loadDirectory = useCallback(async (overrideCoords?: { lat: number; lon: number } | null) => {
    setLoading(true);
    const activeCoords = overrideCoords !== undefined ? overrideCoords : coords;
    const hParams = new URLSearchParams();
    if (search.trim()) hParams.set('search', search.trim());
    if (city.trim()) hParams.set('city', city.trim());
    if (specialization.trim()) hParams.set('specialization', specialization.trim());
    let hPath = `/patient/hospitals?${hParams.toString()}`;
    if (activeCoords) {
      hParams.set('lat', String(activeCoords.lat));
      hParams.set('lon', String(activeCoords.lon));
      hPath = `/patient/hospitals/nearby?${hParams.toString()}`;
    }

    const dParams = new URLSearchParams();
    if (search.trim()) dParams.set('search', search.trim());
    if (city.trim()) dParams.set('city', city.trim());
    if (specialization.trim()) dParams.set('specialization', specialization.trim());

    const [hList, dList] = await Promise.all([
      call<PatientHospital[]>(hPath),
      call<PatientDoctor[]>(`/patient/doctors?${dParams.toString()}`),
    ]);
    if (hList) setHospitals(hList);
    if (dList) setDoctors(dList);
    setLoading(false);
  }, [call, search, city, specialization, coords]);

  useEffect(() => {
    void loadDirectory();
  }, [loadDirectory]);

  function useCurrentLocation() {
    if (!navigator.geolocation) {
      setNotice('Geolocation is unavailable in this browser. Search manually by city or area.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const next = { lat: pos.coords.latitude, lon: pos.coords.longitude };
        setCoords(next);
        setNotice(`Sorted hospitals by distance from your location (${next.lat.toFixed(3)}, ${next.lon.toFixed(3)}).`);
        void loadDirectory(next);
      },
      () => setNotice('Location permission declined. Showing manual directory search.'),
    );
  }

  const loadSlots = useCallback(async (doctorId: string, dateVal: string) => {
    const res = await call<{ slots: Array<{ time: string; scheduled_at: string }> }>(
      `/patient/doctors/${encodeURIComponent(doctorId)}/availability?date=${encodeURIComponent(dateVal)}`,
    );
    const list = res?.slots || [];
    setSlots(list);
    setSelectedSlot(list[0]?.scheduled_at || '');
  }, [call]);

  async function openBookingForDoctor(doc: PatientDoctor) {
    setBookingDoctor(doc);
    setBookMsg('');
    setReason('');
    await loadSlots(doc.id, bookDate);
  }

  async function confirmBooking(ev: FormEvent) {
    ev.preventDefault();
    if (!bookingDoctor || !selectedSlot) return;
    const res = await call<PatientAppointment>('/patient/appointments', {
      method: 'POST',
      body: {
        hospital_id: bookingDoctor.hospital_id,
        doctor_id: bookingDoctor.id,
        department: bookingDoctor.department_name || bookingDoctor.specialization,
        scheduled_at: selectedSlot,
        appointment_type: apptType,
        reason,
      },
    });
    if (res) {
      setBookingDoctor(null);
      setNotice(`Appointment ${res.reference || ''} confirmed with ${bookingDoctor.full_name}!`);
      onBooked();
    }
  }

  const mapItems: FacilityItem[] = hospitals
    .filter((h) => h.latitude != null && h.longitude != null)
    .map((h) => ({
      name: h.name,
      category: h.hospital_type || 'hospital',
      city: h.city,
      address: h.address,
      distance_km: h.distance_km ?? undefined,
      location: { type: 'Point', coordinates: [Number(h.longitude), Number(h.latitude)] },
    }));

  return (
    <div className="hv-stack-md">
      {notice && <div className="hv-banner-ok">{notice}</div>}

      <article className="hv-card">
        <div className="hv-card-head">
          <div><h3>Find Nearby Hospitals &amp; Doctors</h3><p>Live partner directory synced from Admin Portal &amp; OpenStreetMap</p></div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="hv-btn hv-btn-secondary hv-btn-sm" onClick={useCurrentLocation}><MapPin size={14} /> Use My Location</button>
            <button type="button" className="hv-btn hv-btn-ghost hv-btn-sm" onClick={() => setShowMap(!showMap)}>{showMap ? 'Hide Map' : 'Show Map'}</button>
          </div>
        </div>

        <form onSubmit={(e) => { e.preventDefault(); void loadDirectory(); }} className="hv-form-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
          <label>Search Name / Keyword<input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Hospital, doctor, cardiology..." /></label>
          <label>City or Area<input value={city} onChange={(e) => setCity(e.target.value)} placeholder="Mumbai, Guntur..." /></label>
          <label>Specialisation<input value={specialization} onChange={(e) => setSpecialization(e.target.value)} placeholder="Cardiology, Pediatrics..." /></label>
          <div style={{ display: 'flex', alignItems: 'flex-end', gap: 8 }}>
            <button type="submit" className="hv-btn hv-btn-primary"><Search size={14} /> Search</button>
          </div>
        </form>

        <div style={{ display: 'flex', gap: 8, marginTop: 14 }}>
          <button type="button" className={`hv-btn hv-btn-sm ${viewMode === 'hospitals' ? 'hv-btn-primary' : 'hv-btn-secondary'}`} onClick={() => setViewMode('hospitals')}>
            Hospitals ({hospitals.length})
          </button>
          <button type="button" className={`hv-btn hv-btn-sm ${viewMode === 'doctors' ? 'hv-btn-primary' : 'hv-btn-secondary'}`} onClick={() => setViewMode('doctors')}>
            Doctors ({doctors.length})
          </button>
        </div>
      </article>

      {showMap && mapItems.length > 0 && (
        <article className="hv-card">
          <FacilityMap facilities={mapItems} />
        </article>
      )}

      {loading ? (
        <LoadingSection label="Searching verified hospitals and clinicians..." />
      ) : viewMode === 'hospitals' ? (
        hospitals.length ? (
          <div className="hv-cards-grid">
            {hospitals.map((h) => (
              <article key={h.id} className="hv-card">
                <div className="hv-card-head">
                  <div>
                    <h3>{h.name}</h3>
                    <p>{h.address || h.city}{h.distance_km != null ? ` · ${h.distance_km} km away` : ''}</p>
                  </div>
                  <StatusBadge status="active" />
                </div>
                <p style={{ fontSize: 13, color: '#475569' }}>
                  <strong>Specialisations:</strong> {h.specialisations?.length ? h.specialisations.join(', ') : 'General Care'}
                </p>
                <p style={{ fontSize: 13, color: '#475569' }}>
                  <strong>Contact:</strong> {h.phone || 'Front desk available'} &bull; <strong>Doctors:</strong> {h.doctors_count}
                </p>
                {h.doctors?.length > 0 && (
                  <div style={{ marginTop: 10, display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    {h.doctors.slice(0, 3).map((d) => (
                      <button
                        key={d.id}
                        type="button"
                        className="hv-btn hv-btn-secondary hv-btn-xs"
                        onClick={() => void openBookingForDoctor({
                          id: d.id,
                          hospital_id: h.id,
                          hospital_name: h.name,
                          hospital_city: h.city,
                          full_name: d.full_name,
                          specialization: d.specialization,
                          department_name: d.department_name,
                          consultation_fee: d.consultation_fee,
                        })}
                      >
                        Book {d.full_name}
                      </button>
                    ))}
                  </div>
                )}
              </article>
            ))}
          </div>
        ) : (
          <EmptyState title="No matching hospitals" description="Try clearing the city or specialisation filter." />
        )
      ) : doctors.length ? (
        <div className="hv-cards-grid">
          {doctors.map((d) => (
            <article key={d.id} className="hv-card">
              <div className="hv-card-head">
                <div>
                  <h3>{d.full_name}</h3>
                  <p>{d.specialization} &bull; {d.hospital_name}</p>
                </div>
                <StatusBadge status={d.verification_status || 'verified'} />
              </div>
              <p style={{ fontSize: 13, color: '#475569' }}>
                {d.qualification || 'MBBS, MD'} &bull; {d.hospital_city} &bull; Fee: Rs. {d.consultation_fee ?? 500}
              </p>
              <button type="button" className="hv-btn hv-btn-primary hv-btn-sm" style={{ marginTop: 10 }} onClick={() => void openBookingForDoctor(d)}>
                <CalendarCheck2 size={14} /> Check Slots &amp; Book
              </button>
            </article>
          ))}
        </div>
      ) : (
        <EmptyState title="No doctors matched" description="Adjust your search query or view all hospitals." />
      )}

      {bookingDoctor && (
        <div className="hv-modal-backdrop" role="dialog" aria-modal="true">
          <div className="hv-modal" style={{ maxWidth: 520 }}>
            <div className="hv-modal-head">
              <h3>Book Appointment — {bookingDoctor.full_name}</h3>
              <button type="button" className="hv-icon-btn" onClick={() => setBookingDoctor(null)}>✕</button>
            </div>
            <form onSubmit={confirmBooking} className="hv-form-grid">
              <p className="hv-col-span-2 hv-muted">{bookingDoctor.hospital_name} &bull; {bookingDoctor.specialization}</p>
              <label>
                Appointment Date
                <input
                  type="date"
                  required
                  value={bookDate}
                  min={new Date().toISOString().slice(0, 10)}
                  onChange={(e) => {
                    setBookDate(e.target.value);
                    void loadSlots(bookingDoctor.id, e.target.value);
                  }}
                />
              </label>
              <label>
                Consultation Type
                <select value={apptType} onChange={(e) => setApptType(e.target.value as 'in_person' | 'online')}>
                  <option value="in_person">In-Person Visit</option>
                  <option value="online">Online Video Consultation</option>
                </select>
              </label>
              <label className="hv-col-span-2">
                Available Time Slots
                <select required value={selectedSlot} onChange={(e) => setSelectedSlot(e.target.value)}>
                  {slots.length ? slots.map((s) => <option key={s.scheduled_at} value={s.scheduled_at}>{s.time} UTC</option>) : <option value="">No open slots on this date</option>}
                </select>
              </label>
              <label className="hv-col-span-2">
                Reason for Consultation
                <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Describe symptoms or check-up purpose..." />
              </label>
              {bookMsg && <p className="hv-col-span-2">{bookMsg}</p>}
              <div className="hv-col-span-2" style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
                <button type="button" className="hv-btn hv-btn-secondary" onClick={() => setBookingDoctor(null)}>Cancel</button>
                <button type="submit" className="hv-btn hv-btn-primary" disabled={!selectedSlot}>Confirm Booking</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export function PatientAppointmentsView({
  call,
  onBookNew,
}: {
  call: PatientCall;
  onBookNew: () => void;
}) {
  const [filter, setFilter] = useState('all');
  const [items, setItems] = useState<PatientAppointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [queueInfo, setQueueInfo] = useState<string>('');
  const [reschedAppt, setReschedAppt] = useState<PatientAppointment | null>(null);
  const [reqTime, setReqTime] = useState('');
  const [reqReason, setReqReason] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    const res = await call<PatientAppointment[]>(`/patient/appointments?category=${encodeURIComponent(filter)}`);
    if (res) setItems(res);
    setLoading(false);
  }, [call, filter]);

  useEffect(() => {
    void load();
  }, [load]);

  async function checkQueue(id: string) {
    const res = await call<{ in_queue: boolean; patients_ahead?: number; queue_entry?: { token: string; status: string }; message?: string }>(
      `/patient/appointments/${encodeURIComponent(id)}/queue-status`,
    );
    if (res) {
      setQueueInfo(
        res.in_queue && res.queue_entry
          ? `Live Queue Token: ${res.queue_entry.token} (${res.queue_entry.status}) — ${res.patients_ahead ?? 0} patient(s) ahead.`
          : res.message || 'Not checked in yet.',
      );
    }
  }

  async function submitReschedule(ev: FormEvent) {
    ev.preventDefault();
    if (!reschedAppt || !reqTime) return;
    const res = await call(`/patient/appointments/${encodeURIComponent(reschedAppt.id)}/reschedule`, {
      method: 'POST',
      body: { requested_time: reqTime, reason: reqReason },
    });
    if (res) {
      setReschedAppt(null);
      setReqTime('');
      setReqReason('');
      await load();
    }
  }

  return (
    <div className="hv-stack-md">
      {queueInfo && <div className="hv-banner-ok"><Activity size={15} /> {queueInfo}</div>}
      <article className="hv-card">
        <div className="hv-card-head">
          <div><h3>My Appointments</h3><p>Synced live with Admin &amp; Doctor scheduling</p></div>
          <button type="button" className="hv-btn hv-btn-primary hv-btn-sm" onClick={onBookNew}>+ Book Appointment</button>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 14 }}>
          {['all', 'upcoming', 'confirmed', 'completed', 'cancelled', 'reschedule_requested'].map((cat) => (
            <button
              key={cat}
              type="button"
              className={`hv-btn hv-btn-xs ${filter === cat ? 'hv-btn-primary' : 'hv-btn-secondary'}`}
              onClick={() => setFilter(cat)}
            >
              {cat.replace('_', ' ').toUpperCase()}
            </button>
          ))}
        </div>

        {loading ? (
          <LoadingSection label="Loading appointments..." />
        ) : items.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead><tr><th>Ref / Doctor</th><th>Hospital &amp; Dept</th><th>Date &amp; Type</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                {items.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <strong>{a.doctor_name}</strong>
                      <small className="hv-cell-sub">{a.reference || a.id.slice(0, 8)}</small>
                    </td>
                    <td>{a.hospital_name}<small className="hv-cell-sub">{a.department}</small></td>
                    <td>{new Date(a.scheduled_at).toLocaleString()}<small className="hv-cell-sub">{a.appointment_type || 'in_person'}</small></td>
                    <td><StatusBadge status={a.status} /></td>
                    <td>
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        <button type="button" className="hv-btn hv-btn-secondary hv-btn-xs" onClick={() => void checkQueue(a.id)}>Queue</button>
                        {!['completed', 'cancelled'].includes(a.status) && (
                          <>
                            <button type="button" className="hv-btn hv-btn-secondary hv-btn-xs" onClick={() => setReschedAppt(a)}>Reschedule</button>
                            <button type="button" className="hv-btn hv-btn-ghost hv-btn-xs" onClick={async () => {
                              await call(`/patient/appointments/${encodeURIComponent(a.id)}/cancel`, { method: 'PATCH', body: { reason: 'Cancelled by patient' } });
                              await load();
                            }}>Cancel</button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="No appointments found" description="Book an appointment from Find Healthcare." />
        )}
      </article>

      {reschedAppt && (
        <div className="hv-modal-backdrop" role="dialog" aria-modal="true">
          <div className="hv-modal" style={{ maxWidth: 460 }}>
            <div className="hv-modal-head">
              <h3>Request Reschedule</h3>
              <button type="button" className="hv-icon-btn" onClick={() => setReschedAppt(null)}>✕</button>
            </div>
            <form onSubmit={submitReschedule} className="hv-form-grid">
              <label className="hv-col-span-2">
                Preferred Date &amp; Time
                <input type="datetime-local" required value={reqTime} onChange={(e) => setReqTime(e.target.value)} />
              </label>
              <label className="hv-col-span-2">
                Reason
                <textarea rows={2} value={reqReason} onChange={(e) => setReqReason(e.target.value)} />
              </label>
              <div className="hv-col-span-2" style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                <button type="button" className="hv-btn hv-btn-secondary" onClick={() => setReschedAppt(null)}>Close</button>
                <button type="submit" className="hv-btn hv-btn-primary">Submit Request</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
