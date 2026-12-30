import { CalendarClock, CheckCircle2, Mail, Pencil, Plus, Search, ShieldCheck, Stethoscope, Trash2, UserPlus } from 'lucide-react';
import { useEffect, useState } from 'react';
import type { AdminCall, DepartmentRecord, DoctorRecord, DoctorScheduleRecord, HospitalRecord, RoomRecord, StaffRecord } from '../types';
import { EmptyState, LoadingSection, ModalDrawer, StatusBadge } from './AdminUI';

export function DoctorsStaffView({
  mode,
  call,
  isSuperAdmin,
  selectedHospitalId,
  hospitals,
}: {
  mode: 'doctors-all' | 'doctors-schedules' | 'staff-all' | 'staff-roles';
  call: AdminCall;
  isSuperAdmin: boolean;
  selectedHospitalId: string;
  hospitals: HospitalRecord[];
}) {
  const [loading, setLoading] = useState(true);
  const [doctors, setDoctors] = useState<DoctorRecord[]>([]);
  const [departments, setDepartments] = useState<DepartmentRecord[]>([]);
  const [rooms, setRooms] = useState<RoomRecord[]>([]);
  const [schedules, setSchedules] = useState<DoctorScheduleRecord[]>([]);
  const [leaveRequests, setLeaveRequests] = useState<{ id: string; doctor_name: string; start_date: string; end_date: string; reason: string; status: string }[]>([]);
  const [staff, setStaff] = useState<StaffRecord[]>([]);
  const [roleMatrix, setRoleMatrix] = useState<Record<string, { label: string; scope: string; permissions: string[] }>>({});
  const [search, setSearch] = useState('');
  const [deptFilter, setDeptFilter] = useState('all');
  const [notice, setNotice] = useState('');

  // Modals & edit states
  const [docModal, setDocModal] = useState(false);
  const [editingDoc, setEditingDoc] = useState<DoctorRecord | null>(null);
  const [schedModal, setSchedModal] = useState(false);
  const [editingSched, setEditingSched] = useState<DoctorScheduleRecord | null>(null);
  const [staffModal, setStaffModal] = useState(false);
  const [editingStaff, setEditingStaff] = useState<StaffRecord | null>(null);

  // Doctor form
  const [targetHid, setTargetHid] = useState(selectedHospitalId || hospitals[0]?.id || '');
  const [docName, setDocName] = useState('');
  const [docEmail, setDocEmail] = useState('');
  const [docPhone, setDocPhone] = useState('');
  const [docSpec, setDocSpec] = useState('General Medicine');
  const [docDept, setDocDept] = useState('');
  const [docLicense, setDocLicense] = useState('');
  const [docFee, setDocFee] = useState(600);

  // Schedule form
  const [schedDocId, setSchedDocId] = useState('');
  const [schedDay, setSchedDay] = useState('monday');
  const [schedStart, setSchedStart] = useState('09:00');
  const [schedEnd, setSchedEnd] = useState('13:00');
  const [schedDuration, setSchedDuration] = useState(15);
  const [schedRoom, setSchedRoom] = useState('');

  // Staff form
  const [staffName, setStaffName] = useState('');
  const [staffEmail, setStaffEmail] = useState('');
  const [staffPhone, setStaffPhone] = useState('');
  const [staffRole, setStaffRole] = useState('receptionist');
  const [staffDept, setStaffDept] = useState('');
  const [staffShift, setStaffShift] = useState('Morning (08:00-16:00)');

  const scopeParam = selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';

  useEffect(() => {
    setTargetHid((prev) => selectedHospitalId || prev || hospitals[0]?.id || '');
  }, [selectedHospitalId, hospitals]);

  async function refreshAll() {
    setLoading(true);
    const deptReq = call<DepartmentRecord[]>(`/admin/departments${scopeParam}`);
    if (mode === 'doctors-all' || mode === 'doctors-schedules') {
      const [docs, scheds, depts, roomRows, leaves] = await Promise.all([
        call<DoctorRecord[]>(`/admin/doctors${scopeParam}`),
        call<DoctorScheduleRecord[]>(`/admin/doctors/schedules${scopeParam}`),
        deptReq,
        call<RoomRecord[]>(`/admin/rooms${scopeParam}`),
        call<typeof leaveRequests>(`/admin/leave-requests${scopeParam}`),
      ]);
      if (depts) {
        setDepartments(depts);
        if (!docDept && depts[0]) setDocDept(depts[0].name);
      }
      if (roomRows) setRooms(roomRows);
      if (leaves) setLeaveRequests(leaves);
      if (docs) {
        setDoctors(docs);
        if (!schedDocId && docs[0]) setSchedDocId(docs[0].id);
      }
      if (scheds) setSchedules(scheds);
    } else if (mode === 'staff-all' || mode === 'staff-roles') {
      const [st, rolesRes, depts] = await Promise.all([
        call<StaffRecord[]>(`/admin/staff${scopeParam}`),
        call<{ roles: typeof roleMatrix }>(`/admin/staff/roles${scopeParam}`),
        deptReq,
      ]);
      if (depts) {
        setDepartments(depts);
        if (!staffDept && depts[0]) setStaffDept(depts[0].name);
      }
      if (st) setStaff(st);
      if (rolesRes?.roles) setRoleMatrix(rolesRes.roles);
    }
    setLoading(false);
  }

  useEffect(() => {
    void refreshAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, scopeParam]);

  const activeDeptNames = Array.from(
    new Set([
      ...departments.filter((d) => d.status === 'active').map((d) => d.name),
      ...doctors.map((d) => d.department_name).filter(Boolean),
    ]),
  );

  function openNewDoctor() {
    setEditingDoc(null);
    setDocName('');
    setDocEmail('');
    setDocPhone('');
    setDocSpec('General Medicine');
    setDocDept(activeDeptNames[0] || 'General Medicine');
    setDocLicense('');
    setDocFee(600);
    setDocModal(true);
  }

  function openEditDoctor(d: DoctorRecord) {
    setEditingDoc(d);
    setDocName(d.full_name);
    setDocEmail(d.email);
    setDocPhone(d.phone || '');
    setDocSpec(d.specialization || 'General Medicine');
    setDocDept(d.department_name || activeDeptNames[0] || 'General');
    setDocLicense(d.license_number || '');
    setDocFee(d.consultation_fee ?? 500);
    setDocModal(true);
  }

  async function submitDoctor(ev: React.FormEvent) {
    ev.preventDefault();
    const matchedDept = departments.find((d) => d.name === docDept);
    if (editingDoc) {
      const res = await call<DoctorRecord>(`/admin/doctors/${editingDoc.id}`, {
        method: 'PATCH',
        body: {
          full_name: docName,
          phone: docPhone,
          specialization: docSpec,
          department_id: matchedDept?.id || '',
          department_name: docDept || 'General',
          license_number: docLicense,
          consultation_fee: docFee,
        },
      });
      if (res) {
        setDocModal(false);
        setNotice(`Updated doctor ${res.full_name}.`);
        await refreshAll();
      }
      return;
    }

    const res = await call<DoctorRecord>('/admin/doctors', {
      method: 'POST',
      body: {
        hospital_id: selectedHospitalId || targetHid || undefined,
        full_name: docName,
        email: docEmail,
        phone: docPhone,
        specialization: docSpec,
        department_id: matchedDept?.id || '',
        department_name: docDept || 'General',
        license_number: docLicense,
        consultation_fee: docFee,
      },
    });
    if (res) {
      setDocModal(false);
      setNotice(`Doctor ${res.full_name} onboarded (${res.invite_email_status === 'sent' ? 'activation email sent to ' + res.email : 'invite logged: ' + (res.invite_email_status || 'queued')}).`);
      await refreshAll();
    }
  }

  async function verifyDoctor(id: string, decision: 'verified' | 'rejected') {
    const res = await call(`/admin/doctors/${id}/verify`, { method: 'PATCH', body: { decision, note: `Reviewed by admin (${decision})` } });
    if (res) {
      setNotice(`Doctor verification status set to ${decision}.`);
      await refreshAll();
    }
  }

  async function archiveDoctor(d: DoctorRecord) {
    const res = await call(`/admin/doctors/${d.id}`, { method: 'DELETE' });
    if (res) {
      setNotice(`Doctor ${d.full_name} archived.`);
      await refreshAll();
    }
  }

  async function resendDoctorInvite(d: DoctorRecord) {
    const res = await call<{ status: string }>(`/admin/doctors/${d.id}/resend-invite`, { method: 'POST' });
    if (res) {
      setNotice(`Invitation link dispatched to ${d.email} (${res.status}).`);
      await refreshAll();
    }
  }

  function openNewSchedule() {
    setEditingSched(null);
    setSchedDocId(doctors[0]?.id || '');
    setSchedDay('monday');
    setSchedStart('09:00');
    setSchedEnd('13:00');
    setSchedDuration(15);
    setSchedRoom(rooms[0]?.room_number || 'OPD-101');
    setSchedModal(true);
  }

  function openEditSchedule(s: DoctorScheduleRecord) {
    setEditingSched(s);
    setSchedDocId(s.doctor_id);
    setSchedDay(s.day_of_week);
    setSchedStart(s.start_time);
    setSchedEnd(s.end_time);
    setSchedDuration(s.slot_duration_min);
    setSchedRoom(s.room_number || '');
    setSchedModal(true);
  }

  async function submitSchedule(ev: React.FormEvent) {
    ev.preventDefault();
    const doc = doctors.find((d) => d.id === schedDocId);
    if (editingSched) {
      const res = await call<DoctorScheduleRecord>(`/admin/doctors/schedules/${editingSched.id}`, {
        method: 'PATCH',
        body: {
          day_of_week: schedDay,
          start_time: schedStart,
          end_time: schedEnd,
          slot_duration_min: schedDuration,
          room_number: schedRoom,
          department_name: doc?.department_name || editingSched.department_name,
        },
      });
      if (res) {
        setSchedModal(false);
        setNotice(`Updated schedule for ${res.doctor_name}.`);
        await refreshAll();
      }
      return;
    }

    const res = await call<DoctorScheduleRecord>('/admin/doctors/schedules', {
      method: 'POST',
      body: {
        hospital_id: selectedHospitalId || doc?.hospital_id || targetHid || undefined,
        doctor_id: schedDocId,
        department_name: doc?.department_name || 'General',
        day_of_week: schedDay,
        start_time: schedStart,
        end_time: schedEnd,
        slot_duration_min: schedDuration,
        room_number: schedRoom,
      },
    });
    if (res) {
      setSchedModal(false);
      setNotice(`Added ${res.day_of_week} shift (${res.start_time}-${res.end_time}) for ${res.doctor_name}.`);
      await refreshAll();
    }
  }

  async function toggleScheduleLeave(s: DoctorScheduleRecord) {
    const next = s.status === 'leave' ? 'active' : 'leave';
    const res = await call(`/admin/doctors/schedules/${s.id}/leave`, { method: 'PATCH', body: { status: next } });
    if (res) await refreshAll();
  }

  async function deleteSchedule(s: DoctorScheduleRecord) {
    const res = await call(`/admin/doctors/schedules/${s.id}`, { method: 'DELETE' });
    if (res) {
      setNotice(`Deleted ${s.day_of_week} shift for ${s.doctor_name}.`);
      await refreshAll();
    }
  }

  function openNewStaff() {
    setEditingStaff(null);
    setStaffName('');
    setStaffEmail('');
    setStaffPhone('');
    setStaffRole('receptionist');
    setStaffDept(activeDeptNames[0] || 'Front Desk');
    setStaffShift('Morning (08:00-16:00)');
    setStaffModal(true);
  }

  function openEditStaff(s: StaffRecord) {
    setEditingStaff(s);
    setStaffName(s.full_name);
    setStaffEmail(s.email);
    setStaffPhone(s.phone || '');
    setStaffRole(s.role);
    setStaffDept(s.department || 'Operations');
    setStaffShift(s.shift || 'Morning (08:00-16:00)');
    setStaffModal(true);
  }

  async function submitStaff(ev: React.FormEvent) {
    ev.preventDefault();
    if (editingStaff) {
      const res = await call<StaffRecord>(`/admin/staff/${editingStaff.id}`, {
        method: 'PATCH',
        body: { full_name: staffName, phone: staffPhone, role: staffRole, department: staffDept, shift: staffShift },
      });
      if (res) {
        setStaffModal(false);
        setNotice(`Updated staff member ${res.full_name}.`);
        await refreshAll();
      }
      return;
    }

    const res = await call<StaffRecord>('/admin/staff', {
      method: 'POST',
      body: {
        hospital_id: selectedHospitalId || targetHid || undefined,
        full_name: staffName,
        email: staffEmail,
        phone: staffPhone,
        role: staffRole,
        department: staffDept || 'Operations',
        shift: staffShift,
      },
    });
    if (res) {
      setStaffModal(false);
      setNotice(`Staff member ${res.full_name} added as ${res.role}.`);
      await refreshAll();
    }
  }

  async function deleteStaff(s: StaffRecord) {
    const res = await call(`/admin/staff/${s.id}`, { method: 'DELETE' });
    if (res) {
      setNotice(`Removed staff member ${s.full_name}.`);
      await refreshAll();
    }
  }

  if (loading) {
    return <LoadingSection label="Loading doctors, departments & schedules..." />;
  }

  if (mode === 'doctors-schedules') {
    return (
      <div className="hv-stack-md">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Doctor Schedules &amp; Conflict Prevention</h3>
              <p>Weekly shifts prevent overlapping doctor hours and sync rooms/departments dynamically.</p>
            </div>
            <button type="button" className="hv-btn hv-btn-primary" onClick={openNewSchedule} disabled={!doctors.length}>
              <Plus size={16} /> Add Shift
            </button>
          </div>
          {notice && <div className="hv-banner-ok">{notice}</div>}
          {schedules.length ? (
            <div className="hv-table-wrap">
              <table className="hv-table">
                <thead>
                  <tr>
                    <th>Doctor</th>
                    <th>Department</th>
                    <th>Day</th>
                    <th>Hours</th>
                    <th>Room &amp; Slot</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {schedules.map((s) => (
                    <tr key={s.id}>
                      <td><strong>{s.doctor_name}</strong></td>
                      <td>{s.department_name}</td>
                      <td style={{ textTransform: 'capitalize' }}>{s.day_of_week}</td>
                      <td><code>{s.start_time} – {s.end_time}</code></td>
                      <td>{s.room_number || 'OPD'} · {s.slot_duration_min}m</td>
                      <td><StatusBadge status={s.status} /></td>
                      <td>
                        <div className="hv-action-row">
                          <button type="button" className="hv-icon-btn" title="Edit shift" onClick={() => openEditSchedule(s)}>
                            <Pencil size={14} />
                          </button>
                          <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => void toggleScheduleLeave(s)}>
                            {s.status === 'leave' ? 'Mark Active' : 'Mark Leave'}
                          </button>
                          <button type="button" className="hv-icon-btn" title="Delete shift" onClick={() => void deleteSchedule(s)}>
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
              title="No weekly schedules published"
              description={doctors.length ? 'Assign weekly non-overlapping clinic shifts for verified physicians.' : 'Add a verified doctor first to assign schedules.'}
              actionLabel={doctors.length ? 'Add Shift' : undefined}
              onAction={openNewSchedule}
            />
          )}
        </article>

        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Doctor Leave Requests</h3>
              <p>Requests submitted in the Doctor Portal sync here for hospital schedule approval.</p>
            </div>
          </div>
          {leaveRequests.length ? (
            <div className="hv-table-wrap">
              <table className="hv-table">
                <thead><tr><th>Doctor</th><th>Leave Dates</th><th>Reason</th><th>Status</th><th>Decision</th></tr></thead>
                <tbody>
                  {leaveRequests.map((l) => (
                    <tr key={l.id}>
                      <td><strong>{l.doctor_name}</strong></td>
                      <td>{l.start_date} → {l.end_date}</td>
                      <td>{l.reason || '—'}</td>
                      <td><StatusBadge status={l.status} /></td>
                      <td>
                        {l.status === 'pending' ? (
                          <div className="hv-action-row">
                            <button type="button" className="hv-btn hv-btn-xs hv-btn-teal" onClick={async () => { await call(`/admin/leave-requests/${l.id}/approved`, { method: 'PATCH' }); await refreshAll(); }}>Approve</button>
                            <button type="button" className="hv-btn hv-btn-xs hv-btn-rose" onClick={async () => { await call(`/admin/leave-requests/${l.id}/rejected`, { method: 'PATCH' }); await refreshAll(); }}>Reject</button>
                          </div>
                        ) : <span className="hv-muted">Reviewed</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="hv-muted">No pending or reviewed doctor leave requests.</p>
          )}
        </article>

        <ModalDrawer open={schedModal} title={editingSched ? 'Edit Doctor Shift' : 'Add Non-Overlapping Doctor Shift'} onClose={() => setSchedModal(false)}>
          <form onSubmit={submitSchedule} className="hv-form-grid">
            <label className="hv-col-span-2">
              Doctor *
              <select value={schedDocId} onChange={(e) => setSchedDocId(e.target.value)} disabled={Boolean(editingSched)} required>
                {doctors.map((d) => (
                  <option key={d.id} value={d.id}>{d.full_name} ({d.department_name})</option>
                ))}
              </select>
            </label>
            <label>
              Day of Week
              <select value={schedDay} onChange={(e) => setSchedDay(e.target.value)}>
                {['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'].map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </select>
            </label>
            <label>
              Consultation Room
              {rooms.length > 0 ? (
                <select value={schedRoom} onChange={(e) => setSchedRoom(e.target.value)}>
                  <option value="">Select room...</option>
                  {rooms.map((r) => (
                    <option key={r.id} value={r.room_number}>{r.room_number} ({r.department})</option>
                  ))}
                </select>
              ) : (
                <input value={schedRoom} onChange={(e) => setSchedRoom(e.target.value)} placeholder="OPD-102" />
              )}
            </label>
            <label>
              Start Time
              <input type="time" value={schedStart} onChange={(e) => setSchedStart(e.target.value)} required />
            </label>
            <label>
              End Time
              <input type="time" value={schedEnd} onChange={(e) => setSchedEnd(e.target.value)} required />
            </label>
            <label>
              Slot Duration (min)
              <input type="number" min={5} max={90} value={schedDuration} onChange={(e) => setSchedDuration(Number(e.target.value))} />
            </label>
            <div className="hv-col-span-2 hv-wizard-footer">
              <button type="submit" className="hv-btn hv-btn-primary">
                <CalendarClock size={16} /> {editingSched ? 'Update Shift' : 'Save Shift'}
              </button>
            </div>
          </form>
        </ModalDrawer>
      </div>
    );
  }

  if (mode === 'staff-roles') {
    return (
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>RBAC Roles &amp; Permissions Matrix</h3>
            <p>Strict least-privilege roles enforce zero unauthorized access to patient medical records.</p>
          </div>
        </div>
        <div className="hv-role-grid">
          {Object.entries(roleMatrix).map(([key, info]) => (
            <section key={key} className="hv-role-card">
              <div className="hv-role-card-head">
                <strong><ShieldCheck size={15} className="hv-inline-icon" /> {info.label}</strong>
                <span className="hv-chip">{info.scope}</span>
              </div>
              <div className="hv-chip-row">
                {info.permissions.map((perm) => (
                  <span key={perm} className="hv-perm-pill">{perm}</span>
                ))}
              </div>
            </section>
          ))}
        </div>
      </article>
    );
  }

  if (mode === 'staff-all') {
    return (
      <div className="hv-stack-md">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Hospital Staff Directory</h3>
              <p>Create, edit, or remove receptionists, nurses, lab technicians, pharmacists, and admins.</p>
            </div>
            <button type="button" className="hv-btn hv-btn-primary" onClick={openNewStaff} disabled={!hospitals.length}>
              <UserPlus size={16} /> Add Staff
            </button>
          </div>
          {notice && <div className="hv-banner-ok">{notice}</div>}
          {staff.length ? (
            <div className="hv-table-wrap">
              <table className="hv-table">
                <thead>
                  <tr>
                    <th>Staff Member</th>
                    <th>Role</th>
                    <th>Department</th>
                    <th>Shift</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {staff.map((s) => (
                    <tr key={s.id}>
                      <td>
                        <strong>{s.full_name}</strong>
                        <small className="hv-cell-sub">{s.email}</small>
                      </td>
                      <td><span className="hv-chip">{s.role.replace(/_/g, ' ')}</span></td>
                      <td>{s.department || 'Operations'}</td>
                      <td>{s.shift || 'Day Shift'}</td>
                      <td><StatusBadge status={s.status} /></td>
                      <td>
                        <div className="hv-action-row">
                          <button type="button" className="hv-icon-btn" title="Edit staff" onClick={() => openEditStaff(s)}>
                            <Pencil size={14} />
                          </button>
                          <button type="button" className="hv-icon-btn" title="Archive staff" onClick={() => void deleteStaff(s)}>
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
              title="No staff directory entries yet"
              description={hospitals.length ? 'Add receptionists, triage nurses, lab technicians, or hospital admins.' : 'Create a hospital first to onboard staff.'}
              actionLabel={hospitals.length ? 'Add Staff' : undefined}
              onAction={openNewStaff}
            />
          )}
        </article>

        <ModalDrawer open={staffModal} title={editingStaff ? `Edit Staff — ${editingStaff.full_name}` : 'Add Hospital Staff Member'} onClose={() => setStaffModal(false)}>
          <form onSubmit={submitStaff} className="hv-form-grid">
            {!editingStaff && (isSuperAdmin || hospitals.length > 1) && !selectedHospitalId && (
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
              <input required value={staffName} onChange={(e) => setStaffName(e.target.value)} placeholder="e.g. Kiran Kumar" />
            </label>
            {!editingStaff && (
              <label>
                Email *
                <input required type="email" value={staffEmail} onChange={(e) => setStaffEmail(e.target.value)} placeholder="kiran@hospital.org" />
              </label>
            )}
            <label>
              Phone
              <input value={staffPhone} onChange={(e) => setStaffPhone(e.target.value)} placeholder="+91 98765 00000" />
            </label>
            <label>
              Operational Role
              <select value={staffRole} onChange={(e) => setStaffRole(e.target.value)}>
                <option value="receptionist">Front Desk Receptionist</option>
                <option value="nurse">Triage &amp; Ward Nurse</option>
                <option value="lab_technician">Diagnostics Lab Technician</option>
                <option value="pharmacist">Hospital Pharmacist</option>
                <option value="queue_manager">Queue Coordinator</option>
                <option value="hospital_manager">Hospital Manager</option>
                <option value="admin">Hospital Admin (Portal Login)</option>
              </select>
            </label>
            <label>
              Department *
              <select value={staffDept} onChange={(e) => setStaffDept(e.target.value)} required>
                <option value="Front Desk">Front Desk</option>
                <option value="Operations">Operations</option>
                <option value="Emergency">Emergency</option>
                {activeDeptNames.map((dn) => (
                  <option key={dn} value={dn}>{dn}</option>
                ))}
              </select>
            </label>
            <label>
              Shift Timing
              <select value={staffShift} onChange={(e) => setStaffShift(e.target.value)}>
                <option value="Morning (08:00-16:00)">Morning (08:00-16:00)</option>
                <option value="Evening (14:00-22:00)">Evening (14:00-22:00)</option>
                <option value="Night (22:00-06:00)">Night (22:00-06:00)</option>
                <option value="Full Day (09:00-18:00)">Full Day (09:00-18:00)</option>
              </select>
            </label>
            <div className="hv-col-span-2 hv-wizard-footer">
              <button type="submit" className="hv-btn hv-btn-primary">{editingStaff ? 'Save Staff Updates' : 'Save Staff Member'}</button>
            </div>
          </form>
        </ModalDrawer>
      </div>
    );
  }

  const filteredDoctors = doctors.filter((d) => {
    const matchesDept = deptFilter === 'all' || d.department_name === deptFilter;
    const q = search.trim().toLowerCase();
    const matchesSearch = !q || d.full_name.toLowerCase().includes(q) || d.specialization.toLowerCase().includes(q) || d.department_name.toLowerCase().includes(q);
    return matchesDept && matchesSearch;
  });

  return (
    <div className="hv-stack-md">
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>Doctors Registry &amp; Verification</h3>
            <p>Select from hospital departments when adding or editing physicians; syncs directly to Patient slots.</p>
          </div>
          <div className="hv-toolbar">
            <div className="hv-input-icon">
              <Search size={15} />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search doctors..." />
            </div>
            <select value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)}>
              <option value="all">All departments</option>
              {activeDeptNames.map((dn) => (
                <option key={dn} value={dn}>{dn}</option>
              ))}
            </select>
            <button type="button" className="hv-btn hv-btn-primary" onClick={openNewDoctor} disabled={!hospitals.length}>
              <Plus size={16} /> Add Doctor
            </button>
          </div>
        </div>
        {notice && <div className="hv-banner-ok">{notice}</div>}
        {filteredDoctors.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead>
                <tr>
                  <th>Physician</th>
                  <th>Specialization &amp; Dept</th>
                  <th>License</th>
                  <th>Fee</th>
                  <th>Verification</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredDoctors.map((d) => (
                  <tr key={d.id}>
                    <td>
                      <strong><Stethoscope size={14} className="hv-inline-icon" /> {d.full_name}</strong>
                      <small className="hv-cell-sub">{d.email}</small>
                    </td>
                    <td>
                      {d.specialization}
                      <small className="hv-cell-sub">{d.department_name}</small>
                    </td>
                    <td><code>{d.license_number || 'Pending'}</code></td>
                    <td>₹{d.consultation_fee ?? 500}</td>
                    <td>
                      <div className="hv-action-row">
                        <StatusBadge status={d.verification_status} />
                        {d.email_verified ? (
                          <span className="hv-badge hv-badge-emerald">Email Verified</span>
                        ) : (
                          <span className="hv-badge hv-badge-amber">Email Unverified</span>
                        )}
                      </div>
                    </td>
                    <td>
                      <div className="hv-action-row">
                        <button type="button" className="hv-icon-btn" title="Edit doctor" onClick={() => openEditDoctor(d)}>
                          <Pencil size={14} />
                        </button>
                        <button type="button" className="hv-icon-btn" title="Resend activation email link" onClick={() => void resendDoctorInvite(d)}>
                          <Mail size={14} />
                        </button>
                        {d.verification_status !== 'verified' && (
                          <button type="button" className="hv-btn hv-btn-xs hv-btn-teal" onClick={() => void verifyDoctor(d.id, 'verified')}>
                            <CheckCircle2 size={13} /> Verify
                          </button>
                        )}
                        {d.verification_status === 'pending' && (
                          <button type="button" className="hv-btn hv-btn-xs hv-btn-rose" onClick={() => void verifyDoctor(d.id, 'rejected')}>
                            Reject
                          </button>
                        )}
                        <button type="button" className="hv-icon-btn" title="Archive doctor" onClick={() => void archiveDoctor(d)}>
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
            title="No doctors registered in this scope"
            description={hospitals.length ? 'Add a doctor, assign an existing department, and send their workspace login invite.' : 'Create your hospital first before adding doctors.'}
            actionLabel={hospitals.length ? 'Add Doctor' : undefined}
            onAction={openNewDoctor}
          />
        )}
      </article>

      <ModalDrawer
        open={docModal}
        title={editingDoc ? `Edit Physician — ${editingDoc.full_name}` : 'Add & Invite Physician'}
        subtitle="Selects from hospital departments & sends workspace invitation"
        onClose={() => setDocModal(false)}
      >
        <form onSubmit={submitDoctor} className="hv-form-grid">
          {!editingDoc && (isSuperAdmin || hospitals.length > 1) && !selectedHospitalId && (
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
            <input required value={docName} onChange={(e) => setDocName(e.target.value)} placeholder="Dr. Meera Nair" />
          </label>
          {!editingDoc && (
            <label>
              Email *
              <input required type="email" value={docEmail} onChange={(e) => setDocEmail(e.target.value)} placeholder="meera@hospital.org" />
            </label>
          )}
          <label>
            Department *
            {activeDeptNames.length > 0 ? (
              <select value={docDept} onChange={(e) => setDocDept(e.target.value)} required>
                {activeDeptNames.map((dn) => (
                  <option key={dn} value={dn}>{dn}</option>
                ))}
              </select>
            ) : (
              <input required value={docDept} onChange={(e) => setDocDept(e.target.value)} placeholder="Cardiology" />
            )}
          </label>
          <label>
            Specialization *
            <select value={docSpec} onChange={(e) => setDocSpec(e.target.value)}>
              {['General Medicine', 'Cardiology', 'Pediatrics', 'Orthopedics', 'Neurology', 'Gynecology', 'Dermatology', 'ENT', 'Emergency Medicine'].map((sp) => (
                <option key={sp} value={sp}>{sp}</option>
              ))}
            </select>
          </label>
          <label>
            Medical License Number
            <input value={docLicense} onChange={(e) => setDocLicense(e.target.value)} placeholder="NMC-2026-4410" />
          </label>
          <label>
            Phone
            <input value={docPhone} onChange={(e) => setDocPhone(e.target.value)} placeholder="+91 98765 00000" />
          </label>
          <label>
            OPD Fee (₹)
            <input type="number" min={0} value={docFee} onChange={(e) => setDocFee(Number(e.target.value))} />
          </label>
          <div className="hv-col-span-2 hv-wizard-footer">
            <button type="submit" className="hv-btn hv-btn-primary">{editingDoc ? 'Save Physician Changes' : 'Onboard Doctor'}</button>
          </div>
        </form>
      </ModalDrawer>
    </div>
  );
}
