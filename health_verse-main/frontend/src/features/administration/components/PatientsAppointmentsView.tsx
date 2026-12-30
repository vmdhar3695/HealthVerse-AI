import { CalendarPlus, Clock, Lock, Pencil, Search, ShieldCheck, Trash2, UserPlus } from 'lucide-react';
import { useEffect, useState } from 'react';
import type { AdminCall, AppointmentRecord, DepartmentRecord, DoctorRecord, HospitalRecord, OperationalPatientRecord } from '../types';
import { EmptyState, LoadingSection, ModalDrawer, StatusBadge } from './AdminUI';

export function PatientsAppointmentsView({
  mode,
  call,
  isSuperAdmin,
  selectedHospitalId,
  hospitals,
}: {
  mode: 'patients-all' | 'patients-access' | 'appointments-all';
  call: AdminCall;
  isSuperAdmin: boolean;
  selectedHospitalId: string;
  hospitals: HospitalRecord[];
}) {
  const [loading, setLoading] = useState(true);
  const [patients, setPatients] = useState<OperationalPatientRecord[]>([]);
  const [appointments, setAppointments] = useState<AppointmentRecord[]>([]);
  const [departments, setDepartments] = useState<DepartmentRecord[]>([]);
  const [accessRequests, setAccessRequests] = useState<
    { id: string; patient_id: string; doctor_email: string; reason: string; status: string; created_at: string }[]
  >([]);
  const [doctors, setDoctors] = useState<DoctorRecord[]>([]);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [notice, setNotice] = useState('');

  // Modals
  const [patientModal, setPatientModal] = useState(false);
  const [editingPatient, setEditingPatient] = useState<OperationalPatientRecord | null>(null);
  const [apptModal, setApptModal] = useState(false);
  const [reschedAppt, setReschedAppt] = useState<AppointmentRecord | null>(null);
  const [reschedTime, setReschedTime] = useState('');

  // Form states
  const [targetHid, setTargetHid] = useState(selectedHospitalId || hospitals[0]?.id || '');
  const [patName, setPatName] = useState('');
  const [patAge, setPatAge] = useState(32);
  const [patGender, setPatGender] = useState('female');
  const [patPhone, setPatPhone] = useState('');
  const [patEmail, setPatEmail] = useState('');
  const [patBlood, setPatBlood] = useState('O+');

  // Interactive cascade state for booking appointment
  const [apptDept, setApptDept] = useState('');
  const [apptDocId, setApptDocId] = useState('');
  const [apptSelectedPatientId, setApptSelectedPatientId] = useState('');
  const [apptPatientName, setApptPatientName] = useState('');
  const [apptPatientEmail, setApptPatientEmail] = useState('');
  const [apptTime, setApptTime] = useState('');
  const [apptReason, setApptReason] = useState('OPD Consultation');

  const scopeParam = selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';

  useEffect(() => {
    setTargetHid((prev) => selectedHospitalId || prev || hospitals[0]?.id || '');
  }, [selectedHospitalId, hospitals]);

  async function refresh() {
    setLoading(true);
    if (mode === 'patients-all') {
      const rows = await call<OperationalPatientRecord[]>(`/admin/patients${scopeParam}`);
      if (rows) setPatients(rows);
    } else if (mode === 'patients-access') {
      const rows = await call<typeof accessRequests>(`/admin/access-requests${scopeParam}`);
      if (rows) setAccessRequests(rows);
    } else {
      const [appts, docs, depts, pts] = await Promise.all([
        call<AppointmentRecord[]>(`/admin/appointments${scopeParam}`),
        call<DoctorRecord[]>(`/admin/doctors${scopeParam}`),
        call<DepartmentRecord[]>(`/admin/departments${scopeParam}`),
        call<OperationalPatientRecord[]>(`/admin/patients${scopeParam}`),
      ]);
      if (appts) setAppointments(appts);
      if (depts) setDepartments(depts);
      if (pts) setPatients(pts);
      if (docs) {
        setDoctors(docs);
        if (!apptDocId && docs[0]) {
          setApptDocId(docs[0].id);
          setApptDept(docs[0].department_name || '');
        }
      }
    }
    setLoading(false);
  }

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, scopeParam]);

  function openNewPatient() {
    setEditingPatient(null);
    setPatName('');
    setPatAge(32);
    setPatGender('female');
    setPatPhone('');
    setPatEmail('');
    setPatBlood('O+');
    setPatientModal(true);
  }

  function openEditPatient(p: OperationalPatientRecord) {
    setEditingPatient(p);
    setPatName(p.full_name);
    setPatAge(p.age ?? 30);
    setPatGender(p.gender || 'unspecified');
    setPatPhone(p.phone || '');
    setPatEmail(p.email || '');
    setPatBlood(p.blood_group || 'O+');
    setPatientModal(true);
  }

  async function submitWalkinPatient(ev: React.FormEvent) {
    ev.preventDefault();
    if (editingPatient) {
      const res = await call<OperationalPatientRecord>(`/admin/patients/${editingPatient.id}`, {
        method: 'PATCH',
        body: { full_name: patName, age: patAge, gender: patGender, phone: patPhone, email: patEmail, blood_group: patBlood },
      });
      if (res) {
        setPatientModal(false);
        setNotice(`Updated operational profile for ${res.full_name}.`);
        await refresh();
      }
      return;
    }

    const res = await call<OperationalPatientRecord>('/admin/patients', {
      method: 'POST',
      body: {
        hospital_id: selectedHospitalId || targetHid || undefined,
        full_name: patName,
        age: patAge,
        gender: patGender,
        phone: patPhone,
        email: patEmail,
        blood_group: patBlood,
      },
    });
    if (res) {
      setPatientModal(false);
      setNotice(`Registered walk-in patient ${res.full_name} (${res.patient_code}).`);
      await refresh();
    }
  }

  async function archivePatient(p: OperationalPatientRecord) {
    const res = await call(`/admin/patients/${p.id}`, { method: 'DELETE' });
    if (res) {
      setNotice(`Archived patient ${p.full_name}.`);
      await refresh();
    }
  }

  function handleSelectExistingPatient(pid: string) {
    setApptSelectedPatientId(pid);
    const found = patients.find((p) => p.patient_id === pid);
    if (found) {
      setApptPatientName(found.full_name);
      setApptPatientEmail(found.email || '');
    }
  }

  function handleDeptCascadeChange(deptName: string) {
    setApptDept(deptName);
    const matching = doctors.filter((d) => !deptName || d.department_name === deptName);
    setApptDocId(matching[0]?.id || doctors[0]?.id || '');
  }

  async function submitAppointment(ev: React.FormEvent) {
    ev.preventDefault();
    const doc = doctors.find((d) => d.id === apptDocId);
    const iso = new Date(apptTime).toISOString();
    const res = await call<AppointmentRecord>('/admin/appointments', {
      method: 'POST',
      body: {
        hospital_id: selectedHospitalId || doc?.hospital_id || targetHid || undefined,
        doctor_id: apptDocId,
        department: apptDept || doc?.department_name || 'General',
        scheduled_at: iso,
        patient_id: apptSelectedPatientId || undefined,
        patient_name: apptPatientName,
        patient_email: apptPatientEmail,
        reason: apptReason,
      },
    });
    if (res) {
      setApptModal(false);
      setApptSelectedPatientId('');
      setApptPatientName('');
      setApptPatientEmail('');
      setNotice(`Booked appointment ${res.reference} with ${res.doctor_name}.`);
      await refresh();
    }
  }

  async function submitReschedule(ev: React.FormEvent) {
    ev.preventDefault();
    if (!reschedAppt || !reschedTime) return;
    const res = await call(`/admin/appointments/${encodeURIComponent(reschedAppt.id)}/reschedule`, {
      method: 'PATCH',
      body: { new_scheduled_at: new Date(reschedTime).toISOString() },
    });
    if (res) {
      setReschedAppt(null);
      setNotice(`Rescheduled appointment ${reschedAppt.reference || ''}.`);
      await refresh();
    }
  }

  async function transitionAppointment(id: string, action: 'check-in' | 'cancel' | 'complete' | 'no-show') {
    const res = await call(`/admin/appointments/${encodeURIComponent(id)}/${action}`, { method: 'PATCH' });
    if (res) {
      setNotice(`Appointment transitioned to ${action}.`);
      await refresh();
    }
  }

  if (loading) {
    return <LoadingSection label="Loading operational patient & appointment records..." />;
  }

  if (mode === 'patients-access') {
    return (
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>Patient Consent &amp; Access Requests</h3>
            <p>Hospital administrators cannot read private medical charts; access requires explicit patient consent.</p>
          </div>
          <span className="hv-privacy-chip"><Lock size={14} /> Zero-Trust Privacy Active</span>
        </div>
        {accessRequests.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead>
                <tr>
                  <th>Patient ID</th>
                  <th>Requesting Doctor</th>
                  <th>Reason</th>
                  <th>Status</th>
                  <th>Requested</th>
                </tr>
              </thead>
              <tbody>
                {accessRequests.map((r) => (
                  <tr key={r.id}>
                    <td><code>{r.patient_id}</code></td>
                    <td>{r.doctor_email}</td>
                    <td>{r.reason}</td>
                    <td><StatusBadge status={r.status} /></td>
                    <td>{new Date(r.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState
            title="No pending patient record access requests"
            description="When doctors request longitudinal Passport access, requests remain gated behind patient consent."
          />
        )}
      </article>
    );
  }

  if (mode === 'patients-all') {
    const filtered = patients.filter((p) => {
      const q = search.trim().toLowerCase();
      return !q || p.full_name.toLowerCase().includes(q) || p.patient_code.toLowerCase().includes(q) || (p.phone || '').includes(q);
    });

    return (
      <div className="hv-stack-md">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Operational Patient Directory</h3>
              <p>Register, edit, or archive walk-in patient demographics. Clinical charts stay RBAC-locked.</p>
            </div>
            <div className="hv-toolbar">
              <div className="hv-input-icon">
                <Search size={15} />
                <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search code, name, phone..." />
              </div>
              <button type="button" className="hv-btn hv-btn-primary" onClick={openNewPatient} disabled={!hospitals.length}>
                <UserPlus size={16} /> Register Walk-in Patient
              </button>
            </div>
          </div>
          {notice && <div className="hv-banner-ok">{notice}</div>}
          <div className="hv-privacy-banner">
            <ShieldCheck size={16} />
            <span>RBAC Guardrail: Clinical records, diagnoses, and HealthTwin scores are hidden in Admin views.</span>
          </div>
          {filtered.length ? (
            <div className="hv-table-wrap">
              <table className="hv-table">
                <thead>
                  <tr>
                    <th>Patient Code</th>
                    <th>Name &amp; Demographics</th>
                    <th>Contact</th>
                    <th>Blood Group</th>
                    <th>Visits</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((p) => (
                    <tr key={p.id}>
                      <td><code>{p.patient_code}</code></td>
                      <td>
                        <strong>{p.full_name}</strong>
                        <small className="hv-cell-sub">{p.age ?? '—'} yrs · {p.gender || 'unspecified'}</small>
                      </td>
                      <td>
                        {p.phone || '—'}
                        <small className="hv-cell-sub">{p.email || 'No email'}</small>
                      </td>
                      <td><span className="hv-chip">{p.blood_group || 'N/A'}</span></td>
                      <td>{p.appointment_count ?? 0}</td>
                      <td><StatusBadge status={p.status} /></td>
                      <td>
                        <div className="hv-action-row">
                          <button type="button" className="hv-icon-btn" title="Edit patient" onClick={() => openEditPatient(p)}>
                            <Pencil size={14} />
                          </button>
                          <button type="button" className="hv-icon-btn" title="Archive patient" onClick={() => void archivePatient(p)}>
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState
              title="No operational patients registered"
              description={hospitals.length ? 'Register walk-in patients to issue PAT-YYYY-NNNN codes and book OPD appointments.' : 'Create a hospital first to register patients.'}
              actionLabel={hospitals.length ? 'Register Patient' : undefined}
              onAction={openNewPatient}
            />
          )}
        </article>

        <ModalDrawer open={patientModal} title={editingPatient ? `Edit Patient — ${editingPatient.patient_code}` : 'Register Walk-in Patient'} onClose={() => setPatientModal(false)}>
          <form onSubmit={submitWalkinPatient} className="hv-form-grid">
            {!editingPatient && (isSuperAdmin || hospitals.length > 1) && !selectedHospitalId && (
              <label className="hv-col-span-2">
                Hospital *
                <select value={targetHid} onChange={(e) => setTargetHid(e.target.value)} required>
                  {hospitals.map((h) => (
                    <option key={h.id} value={h.id}>{h.name}</option>
                  ))}
                </select>
              </label>
            )}
            <label>
              Full Name *
              <input required value={patName} onChange={(e) => setPatName(e.target.value)} placeholder="Patient full name" />
            </label>
            <label>
              Age
              <input type="number" min={0} max={130} value={patAge} onChange={(e) => setPatAge(Number(e.target.value))} />
            </label>
            <label>
              Gender
              <select value={patGender} onChange={(e) => setPatGender(e.target.value)}>
                <option value="female">Female</option>
                <option value="male">Male</option>
                <option value="other">Other</option>
              </select>
            </label>
            <label>
              Blood Group
              <select value={patBlood} onChange={(e) => setPatBlood(e.target.value)}>
                {['O+', 'O-', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-'].map((bg) => (
                  <option key={bg} value={bg}>{bg}</option>
                ))}
              </select>
            </label>
            <label>
              Phone Number
              <input value={patPhone} onChange={(e) => setPatPhone(e.target.value)} placeholder="+91 98765 00000" />
            </label>
            <label>
              Email (optional)
              <input type="email" value={patEmail} onChange={(e) => setPatEmail(e.target.value)} placeholder="patient@example.com" />
            </label>
            <div className="hv-col-span-2 hv-wizard-footer">
              <button type="submit" className="hv-btn hv-btn-primary">{editingPatient ? 'Save Patient Updates' : 'Create Patient Code'}</button>
            </div>
          </form>
        </ModalDrawer>
      </div>
    );
  }

  const bookingDeptNames = Array.from(
    new Set([
      ...departments.filter((d) => d.status === 'active').map((d) => d.name),
      ...doctors.map((d) => d.department_name).filter(Boolean),
    ]),
  );
  const filteredDoctorsForDept = doctors.filter((d) => !apptDept || d.department_name === apptDept);

  const filteredAppts = appointments.filter((a) => {
    const st = statusFilter === 'all' || a.status === statusFilter;
    const q = search.trim().toLowerCase();
    const match = !q || (a.reference || '').toLowerCase().includes(q) || (a.doctor_name || '').toLowerCase().includes(q) || a.department.toLowerCase().includes(q) || (a.patient_name || '').toLowerCase().includes(q);
    return st && match;
  });

  return (
    <div className="hv-stack-md">
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>Appointments &amp; Check-In Desk</h3>
            <p>Select Department → Doctor → Patient to schedule appointments without double-booking.</p>
          </div>
          <div className="hv-toolbar">
            <div className="hv-input-icon">
              <Search size={15} />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search ref, doctor, dept..." />
            </div>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="all">All statuses</option>
              <option value="booked">Booked</option>
              <option value="checked_in">Checked in</option>
              <option value="in_consultation">In consultation</option>
              <option value="completed">Completed</option>
              <option value="cancelled">Cancelled</option>
            </select>
            <button type="button" className="hv-btn hv-btn-primary" onClick={() => setApptModal(true)} disabled={!doctors.length}>
              <CalendarPlus size={16} /> Book Appointment
            </button>
          </div>
        </div>
        {notice && <div className="hv-banner-ok">{notice}</div>}
        {filteredAppts.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead>
                <tr>
                  <th>Reference</th>
                  <th>Physician &amp; Dept</th>
                  <th>Patient Label</th>
                  <th>Scheduled Time</th>
                  <th>Status</th>
                  <th>Desk Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredAppts.map((a) => (
                  <tr key={a.id}>
                    <td><code>{a.reference || a.id.slice(0, 8)}</code></td>
                    <td>
                      <strong>{a.doctor_name || 'Assigned Doctor'}</strong>
                      <small className="hv-cell-sub">{a.department}</small>
                    </td>
                    <td>{a.patient_name || 'Booked Patient'}</td>
                    <td>{new Date(a.scheduled_at).toLocaleString()}</td>
                    <td><StatusBadge status={a.status} /></td>
                    <td>
                      <div className="hv-action-row">
                        {a.status === 'booked' && (
                          <>
                            <button type="button" className="hv-btn hv-btn-xs hv-btn-teal" onClick={() => void transitionAppointment(a.id, 'check-in')}>
                              Check In
                            </button>
                            <button
                              type="button"
                              className="hv-btn hv-btn-xs hv-btn-secondary"
                              onClick={() => {
                                setReschedAppt(a);
                                setReschedTime('');
                              }}
                            >
                              <Clock size={12} /> Reschedule
                            </button>
                            <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => void transitionAppointment(a.id, 'no-show')}>
                              No Show
                            </button>
                            <button type="button" className="hv-btn hv-btn-xs hv-btn-rose" onClick={() => void transitionAppointment(a.id, 'cancel')}>
                              Cancel
                            </button>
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
          <EmptyState
            title="No appointments match filter"
            description={doctors.length ? 'Book an appointment using the interactive Department/Doctor dropdowns.' : 'Add a hospital department and doctor first to schedule appointments.'}
            actionLabel={doctors.length ? 'Book Appointment' : undefined}
            onAction={() => setApptModal(true)}
          />
        )}
      </article>

      <ModalDrawer open={apptModal} title="Book Desk Appointment" subtitle="Cascading Department → Doctor → Registered Patient selector" onClose={() => setApptModal(false)}>
        <form onSubmit={submitAppointment} className="hv-form-grid">
          <label>
            1. Department
            <select value={apptDept} onChange={(e) => handleDeptCascadeChange(e.target.value)}>
              <option value="">All departments</option>
              {bookingDeptNames.map((dn) => (
                <option key={dn} value={dn}>{dn}</option>
              ))}
            </select>
          </label>
          <label>
            2. Doctor *
            <select value={apptDocId} onChange={(e) => setApptDocId(e.target.value)} required>
              {filteredDoctorsForDept.map((d) => (
                <option key={d.id} value={d.id}>{d.full_name} ({d.department_name})</option>
              ))}
            </select>
          </label>
          <label className="hv-col-span-2">
            3. Select Registered Patient (or type walk-in below)
            <select value={apptSelectedPatientId} onChange={(e) => handleSelectExistingPatient(e.target.value)}>
              <option value="">-- Enter Walk-in / New Patient Details --</option>
              {patients.map((p) => (
                <option key={p.id} value={p.patient_id}>{p.patient_code} — {p.full_name} ({p.phone || 'no phone'})</option>
              ))}
            </select>
          </label>
          <label>
            Patient Name *
            <input required value={apptPatientName} onChange={(e) => setApptPatientName(e.target.value)} placeholder="Patient full name" />
          </label>
          <label>
            Patient Email (receipt)
            <input type="email" value={apptPatientEmail} onChange={(e) => setApptPatientEmail(e.target.value)} placeholder="patient@example.com" />
          </label>
          <label>
            Date &amp; Time *
            <input type="datetime-local" required value={apptTime} onChange={(e) => setApptTime(e.target.value)} />
          </label>
          <label>
            Visit Reason
            <input value={apptReason} onChange={(e) => setApptReason(e.target.value)} />
          </label>
          <div className="hv-col-span-2 hv-wizard-footer">
            <button type="submit" className="hv-btn hv-btn-primary">Confirm Booking</button>
          </div>
        </form>
      </ModalDrawer>

      <ModalDrawer open={Boolean(reschedAppt)} title={`Reschedule Appointment ${reschedAppt?.reference || ''}`} onClose={() => setReschedAppt(null)}>
        <form onSubmit={submitReschedule} className="hv-form-grid">
          <label className="hv-col-span-2">
            New Date &amp; Time *
            <input type="datetime-local" required value={reschedTime} onChange={(e) => setReschedTime(e.target.value)} />
          </label>
          <div className="hv-col-span-2 hv-wizard-footer">
            <button type="submit" className="hv-btn hv-btn-primary">Save New Time</button>
          </div>
        </form>
      </ModalDrawer>
    </div>
  );
}
