import { Building2, Check, CheckCircle2, Layers, Pencil, Plus, Search, ShieldAlert, Trash2, XCircle } from 'lucide-react';
import { useEffect, useState } from 'react';
import type { AdminCall, DepartmentRecord, HospitalRecord } from '../types';
import { EmptyState, LoadingSection, LocationPickerMap, ModalDrawer, StatusBadge } from './AdminUI';

export function HospitalsDepartmentsView({
  mode,
  call,
  isSuperAdmin,
  selectedHospitalId,
  hospitals,
  onHospitalsChanged,
}: {
  mode: 'hospitals-all' | 'hospitals-add' | 'hospitals-departments' | 'hospitals-facilities';
  call: AdminCall;
  isSuperAdmin: boolean;
  selectedHospitalId: string;
  hospitals: HospitalRecord[];
  onHospitalsChanged: () => Promise<void>;
}) {
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [departments, setDepartments] = useState<DepartmentRecord[]>([]);
  const [notice, setNotice] = useState('');
  const [stepHint, setStepHint] = useState('');

  // Hospital edit modal
  const [editHospital, setEditHospital] = useState<HospitalRecord | null>(null);

  // Department add / edit modal
  const [deptModalOpen, setDeptModalOpen] = useState(false);
  const [editingDept, setEditingDept] = useState<DepartmentRecord | null>(null);
  const [deptHospitalId, setDeptHospitalId] = useState(selectedHospitalId || hospitals[0]?.id || '');
  const [deptName, setDeptName] = useState('');
  const [deptFloor, setDeptFloor] = useState('1st Floor');
  const [deptFee, setDeptFee] = useState(500);
  const [deptDesc, setDeptDesc] = useState('');

  // Multi-step hospital wizard state (step 1 -> step 2 -> step 3 strict progression)
  const [step, setStep] = useState(1);
  const [maxUnlockedStep, setMaxUnlockedStep] = useState(1);
  const [name, setName] = useState('');
  const [hospitalType, setHospitalType] = useState<'private' | 'government' | 'charitable' | 'clinic' | 'specialty'>('private');
  const [regNo, setRegNo] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [adminEmail, setAdminEmail] = useState('');
  const [address, setAddress] = useState('');
  const [city, setCity] = useState('');
  const [stateName, setStateName] = useState('');
  const [pincode, setPincode] = useState('');
  const [latitude, setLatitude] = useState(16.3067);
  const [longitude, setLongitude] = useState(80.4365);
  const [facilitiesText, setFacilitiesText] = useState('Emergency, ICU, Diagnostics Lab, Pharmacy');
  const [deptsText, setDeptsText] = useState('General Medicine, Cardiology, Pediatrics');
  const [emergency24x7, setEmergency24x7] = useState(true);
  const [icuAvailable, setIcuAvailable] = useState(true);
  const [ambulanceAvailable, setAmbulanceAvailable] = useState(true);
  const [autoApprove, setAutoApprove] = useState(true);

  const scopeParam = selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';

  useEffect(() => {
    setDeptHospitalId((prev) => selectedHospitalId || prev || hospitals[0]?.id || '');
  }, [selectedHospitalId, hospitals]);

  async function loadDepartments() {
    setLoading(true);
    const rows = await call<DepartmentRecord[]>(`/admin/departments${scopeParam}`);
    if (rows) setDepartments(rows);
    setLoading(false);
  }

  useEffect(() => {
    if (mode === 'hospitals-departments') {
      void loadDepartments();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, scopeParam]);

  const step1Valid = name.trim().length >= 2;
  const step2Valid = city.trim().length >= 2;

  function goToNextStep() {
    setStepHint('');
    if (step === 1) {
      if (!step1Valid) {
        setStepHint('Enter a hospital name (at least 2 characters) before moving to Location & Pin.');
        return;
      }
      setMaxUnlockedStep((m) => Math.max(m, 2));
      setStep(2);
    } else if (step === 2) {
      if (!step2Valid) {
        setStepHint('Enter a city or click on the map / search an address before moving to Departments & Services.');
        return;
      }
      setMaxUnlockedStep((m) => Math.max(m, 3));
      setStep(3);
    }
  }

  async function handleHospitalAction(hid: string, action: 'approve' | 'reject' | 'suspend') {
    const res = await call(`/admin/hospitals/${hid}/${action}`, { method: 'PATCH', body: { reason: `Updated to ${action}` } });
    if (res) {
      setNotice(`Hospital status updated to ${action}.`);
      await onHospitalsChanged();
    }
  }

  async function handleArchiveHospital(hid: string) {
    const res = await call(`/admin/hospitals/${hid}`, { method: 'DELETE' });
    if (res) {
      setNotice('Hospital archived.');
      await onHospitalsChanged();
    }
  }

  async function submitHospitalEdit(ev: React.FormEvent) {
    ev.preventDefault();
    if (!editHospital) return;
    const res = await call<HospitalRecord>(`/admin/hospitals/${editHospital.id}`, {
      method: 'PATCH',
      body: {
        name: editHospital.name,
        city: editHospital.city,
        state: editHospital.state,
        phone: editHospital.phone,
        email: editHospital.email,
        address: editHospital.address,
        registration_number: editHospital.registration_number,
        emergency_24x7: editHospital.emergency_24x7,
        icu_available: editHospital.icu_available,
        ambulance_available: editHospital.ambulance_available,
      },
    });
    if (res) {
      setEditHospital(null);
      setNotice(`Updated hospital "${res.name}".`);
      await onHospitalsChanged();
    }
  }

  async function submitHospitalWizard(ev: React.FormEvent) {
    ev.preventDefault();
    if (!step1Valid || !step2Valid) return;
    const res = await call<HospitalRecord>('/admin/hospitals', {
      method: 'POST',
      body: {
        name,
        hospital_type: hospitalType,
        registration_number: regNo,
        email,
        phone,
        admin_email: adminEmail,
        address,
        city,
        state: stateName,
        pincode,
        latitude,
        longitude,
        facilities: facilitiesText.split(',').map((s) => s.trim()).filter(Boolean),
        departments: deptsText.split(',').map((s) => s.trim()).filter(Boolean),
        emergency_24x7: emergency24x7,
        icu_available: icuAvailable,
        ambulance_available: ambulanceAvailable,
        auto_approve: autoApprove,
      },
    });
    if (res) {
      setNotice(`Hospital "${res.name}" saved (${res.status}) with ${deptsText.split(',').filter((s) => s.trim()).length} departments.`);
      setStep(1);
      setMaxUnlockedStep(1);
      setName('');
      setCity('');
      setAddress('');
      setRegNo('');
      setEmail('');
      setPhone('');
      setAdminEmail('');
      await onHospitalsChanged();
    }
  }

  function openNewDeptModal() {
    setEditingDept(null);
    setDeptName('');
    setDeptFloor('1st Floor');
    setDeptFee(500);
    setDeptDesc('');
    setDeptModalOpen(true);
  }

  function openEditDeptModal(d: DepartmentRecord) {
    setEditingDept(d);
    setDeptHospitalId(d.hospital_id);
    setDeptName(d.name);
    setDeptFloor(d.floor || '1st Floor');
    setDeptFee(d.consultation_fee ?? 500);
    setDeptDesc(d.description || '');
    setDeptModalOpen(true);
  }

  async function submitDepartment(ev: React.FormEvent) {
    ev.preventDefault();
    if (editingDept) {
      const res = await call<DepartmentRecord>(`/admin/departments/${editingDept.id}`, {
        method: 'PATCH',
        body: { name: deptName, floor: deptFloor, consultation_fee: deptFee, description: deptDesc },
      });
      if (res) {
        setDeptModalOpen(false);
        setNotice(`Updated department "${res.name}".`);
        await loadDepartments();
        await onHospitalsChanged();
      }
      return;
    }

    const targetHid = selectedHospitalId || deptHospitalId;
    const res = await call<DepartmentRecord>('/admin/departments', {
      method: 'POST',
      body: {
        hospital_id: targetHid || undefined,
        name: deptName,
        floor: deptFloor,
        consultation_fee: deptFee,
        description: deptDesc,
      },
    });
    if (res) {
      setDeptModalOpen(false);
      setNotice(`Department "${res.name}" added and available in Doctor & Appointment dropdowns.`);
      await loadDepartments();
      await onHospitalsChanged();
    }
  }

  async function toggleDepartment(d: DepartmentRecord) {
    const nextStatus = d.status === 'active' ? 'inactive' : 'active';
    const res = await call(`/admin/departments/${d.id}`, { method: 'PATCH', body: { status: nextStatus } });
    if (res) {
      setNotice(`Department "${d.name}" set to ${nextStatus}.`);
      await loadDepartments();
      await onHospitalsChanged();
    }
  }

  async function deleteDepartment(d: DepartmentRecord) {
    const res = await call(`/admin/departments/${d.id}`, { method: 'DELETE' });
    if (res) {
      setNotice(`Department "${d.name}" archived.`);
      await loadDepartments();
      await onHospitalsChanged();
    }
  }

  const filteredHospitals = hospitals.filter((h) => {
    const matchesStatus = statusFilter === 'all' || (h.status || (h.active ? 'approved' : 'pending')) === statusFilter;
    const q = search.trim().toLowerCase();
    const matchesQuery = !q || h.name.toLowerCase().includes(q) || h.city.toLowerCase().includes(q) || (h.registration_number || '').toLowerCase().includes(q);
    return matchesStatus && matchesQuery;
  });

  if (mode === 'hospitals-add') {
    return (
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>Hospital Onboarding Wizard</h3>
            <p>Complete Step 1 (Basics) → Step 2 (OpenStreetMap Location) → Step 3 (Departments &amp; Facilities) sequentially.</p>
          </div>
          <div className="hv-step-pills">
            {[
              { n: 1, title: '1. Identity' },
              { n: 2, title: '2. Location' },
              { n: 3, title: '3. Services' },
            ].map(({ n, title }) => {
              const unlocked = n <= maxUnlockedStep && (n < 2 || step1Valid) && (n < 3 || step2Valid);
              const isDone = n < step || (n === 1 && step1Valid && maxUnlockedStep > 1) || (n === 2 && step2Valid && maxUnlockedStep > 2);
              return (
                <button
                  key={n}
                  type="button"
                  disabled={!unlocked}
                  className={step === n ? 'active' : isDone ? 'done' : ''}
                  onClick={() => unlocked && setStep(n)}
                >
                  {isDone && step !== n && <Check size={13} className="hv-inline-icon" />}
                  {title}
                </button>
              );
            })}
          </div>
        </div>
        {notice && <div className="hv-banner-ok">{notice}</div>}
        {stepHint && <div className="hv-privacy-banner">{stepHint}</div>}

        <form onSubmit={submitHospitalWizard} className="hv-wizard-form">
          {step === 1 && (
            <div className="hv-form-grid">
              <label>
                Hospital Name *
                <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Guntur Rural Multispecialty Hospital" />
              </label>
              <label>
                Hospital Type
                <select value={hospitalType} onChange={(e) => setHospitalType(e.target.value as typeof hospitalType)}>
                  <option value="private">Private</option>
                  <option value="government">Government</option>
                  <option value="charitable">Charitable Trust</option>
                  <option value="clinic">Primary Clinic</option>
                  <option value="specialty">Specialty Center</option>
                </select>
              </label>
              <label>
                Registration / License Number
                <input value={regNo} onChange={(e) => setRegNo(e.target.value)} placeholder="e.g. REG-AP-2026-041" />
              </label>
              <label>
                Hospital Contact Email
                <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="info@hospital.org" />
              </label>
              <label>
                Hospital Phone
                <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+91 98765 43210" />
              </label>
              {isSuperAdmin && (
                <label>
                  Assign Hospital Admin Email (Auto-invited)
                  <input type="email" value={adminEmail} onChange={(e) => setAdminEmail(e.target.value)} placeholder="admin@hospital.org" />
                </label>
              )}
            </div>
          )}

          {step === 2 && (
            <div className="hv-stack-md">
              <div className="hv-form-grid">
                <label>
                  City / Town *
                  <input required value={city} onChange={(e) => setCity(e.target.value)} placeholder="City (auto-fills from map click or search)" />
                </label>
                <label>
                  State
                  <input value={stateName} onChange={(e) => setStateName(e.target.value)} placeholder="State" />
                </label>
                <label>
                  Pincode
                  <input value={pincode} onChange={(e) => setPincode(e.target.value)} placeholder="522001" />
                </label>
                <label className="hv-col-span-2">
                  Street Address
                  <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="Full address or click on the map below" />
                </label>
              </div>
              <LocationPickerMap
                latitude={latitude}
                longitude={longitude}
                call={call}
                onSelect={(c) => {
                  setLatitude(c.latitude);
                  setLongitude(c.longitude);
                  if (c.address) setAddress(c.address);
                  if (c.city) setCity(c.city);
                  if (c.state) setStateName(c.state);
                  if (c.pincode) setPincode(c.pincode);
                }}
              />
            </div>
          )}

          {step === 3 && (
            <div className="hv-form-grid">
              <label className="hv-col-span-2">
                Initial Clinical Departments (comma-separated — creates selectable departments)
                <input value={deptsText} onChange={(e) => setDeptsText(e.target.value)} />
              </label>
              <label className="hv-col-span-2">
                Facilities &amp; Services (comma-separated)
                <input value={facilitiesText} onChange={(e) => setFacilitiesText(e.target.value)} />
              </label>
              <label className="hv-checkbox">
                <input type="checkbox" checked={emergency24x7} onChange={(e) => setEmergency24x7(e.target.checked)} />
                24x7 Emergency Unit Active
              </label>
              <label className="hv-checkbox">
                <input type="checkbox" checked={icuAvailable} onChange={(e) => setIcuAvailable(e.target.checked)} />
                ICU Critical Care Beds Available
              </label>
              <label className="hv-checkbox">
                <input type="checkbox" checked={ambulanceAvailable} onChange={(e) => setAmbulanceAvailable(e.target.checked)} />
                Ambulance Fleet Dispatched
              </label>
              {isSuperAdmin && (
                <label className="hv-checkbox">
                  <input type="checkbox" checked={autoApprove} onChange={(e) => setAutoApprove(e.target.checked)} />
                  Approve &amp; Activate Immediately in Patient Portal
                </label>
              )}
            </div>
          )}

          <div className="hv-wizard-footer">
            {step > 1 && (
              <button type="button" className="hv-btn hv-btn-secondary" onClick={() => setStep((s) => s - 1)}>
                ← Back
              </button>
            )}
            {step < 3 ? (
              <button type="button" className="hv-btn hv-btn-primary" onClick={goToNextStep}>
                Save &amp; Continue →
              </button>
            ) : (
              <button type="submit" className="hv-btn hv-btn-teal" disabled={!step1Valid || !step2Valid}>
                <CheckCircle2 size={16} /> Finish &amp; Provision Hospital
              </button>
            )}
          </div>
        </form>
      </article>
    );
  }

  if (mode === 'hospitals-departments') {
    if (loading) return <LoadingSection label="Loading hospital departments..." />;
    return (
      <div className="hv-stack-md">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Hospital Clinical Departments</h3>
              <p>Active departments automatically populate Doctor, Staff, Room, and Appointment dropdowns.</p>
            </div>
            <button type="button" className="hv-btn hv-btn-primary" onClick={openNewDeptModal} disabled={!hospitals.length}>
              <Plus size={16} /> Add Department
            </button>
          </div>
          {notice && <div className="hv-banner-ok">{notice}</div>}
          {departments.length ? (
            <div className="hv-table-wrap">
              <table className="hv-table">
                <thead>
                  <tr>
                    <th>Department</th>
                    <th>Code</th>
                    <th>Floor</th>
                    <th>Doctors</th>
                    <th>Queue Waiting</th>
                    <th>OPD Fee</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {departments.map((d) => (
                    <tr key={d.id}>
                      <td>
                        <strong>{d.name}</strong>
                        <small className="hv-cell-sub">{d.description || 'Outpatient & inpatient services'}</small>
                      </td>
                      <td><code>{d.code}</code></td>
                      <td>{d.floor || 'Ground'}</td>
                      <td>{d.doctor_count ?? 0}</td>
                      <td>{d.queue_waiting ?? 0}</td>
                      <td>₹{d.consultation_fee ?? 500}</td>
                      <td><StatusBadge status={d.status} /></td>
                      <td>
                        <div className="hv-action-row">
                          <button type="button" className="hv-icon-btn" title="Edit department" onClick={() => openEditDeptModal(d)}>
                            <Pencil size={14} />
                          </button>
                          <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => void toggleDepartment(d)}>
                            {d.status === 'active' ? 'Deactivate' : 'Activate'}
                          </button>
                          <button type="button" className="hv-icon-btn" title="Archive department" onClick={() => void deleteDepartment(d)}>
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
              title="No departments configured"
              description={hospitals.length ? 'Create clinical departments such as Cardiology, Pediatrics, or Emergency.' : 'Create your hospital first to add departments.'}
              actionLabel={hospitals.length ? 'Add Department' : undefined}
              onAction={openNewDeptModal}
            />
          )}
        </article>

        <ModalDrawer
          open={deptModalOpen}
          title={editingDept ? `Edit Department — ${editingDept.name}` : 'Add Clinical Department'}
          subtitle="Departments synchronize across Doctors, Appointments, Queues & Patient Booking"
          onClose={() => setDeptModalOpen(false)}
        >
          <form onSubmit={submitDepartment} className="hv-form-grid">
            {!editingDept && !selectedHospitalId && hospitals.length > 0 && (
              <label className="hv-col-span-2">
                Target Hospital *
                <select value={deptHospitalId} onChange={(e) => setDeptHospitalId(e.target.value)} required>
                  {hospitals.map((h) => (
                    <option key={h.id} value={h.id}>{h.name} ({h.city})</option>
                  ))}
                </select>
              </label>
            )}
            <label>
              Department Name *
              <input required value={deptName} onChange={(e) => setDeptName(e.target.value)} placeholder="e.g. Orthopedics" />
            </label>
            <label>
              Floor / Wing
              <input value={deptFloor} onChange={(e) => setDeptFloor(e.target.value)} placeholder="2nd Floor" />
            </label>
            <label>
              OPD Consultation Fee (₹)
              <input type="number" min={0} value={deptFee} onChange={(e) => setDeptFee(Number(e.target.value))} />
            </label>
            <label className="hv-col-span-2">
              Description
              <input value={deptDesc} onChange={(e) => setDeptDesc(e.target.value)} placeholder="Clinical focus and triage scope" />
            </label>
            <div className="hv-col-span-2 hv-wizard-footer">
              <button type="submit" className="hv-btn hv-btn-primary">{editingDept ? 'Save Changes' : 'Create Department'}</button>
            </div>
          </form>
        </ModalDrawer>
      </div>
    );
  }

  return (
    <div className="hv-stack-md">
      <article className="hv-card">
        <div className="hv-card-head">
          <div>
            <h3>{mode === 'hospitals-facilities' ? 'Hospital Facilities & Service Matrix' : 'All Partner Hospitals'}</h3>
            <p>Edit details, verify facility coordinates, departments, bed readiness, and status.</p>
          </div>
          <div className="hv-toolbar">
            <div className="hv-input-icon">
              <Search size={15} />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Filter by hospital or city..." />
            </div>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="all">All statuses</option>
              <option value="approved">Approved</option>
              <option value="pending">Pending</option>
              <option value="suspended">Suspended</option>
              <option value="rejected">Rejected</option>
            </select>
          </div>
        </div>
        {notice && <div className="hv-banner-ok">{notice}</div>}
        {filteredHospitals.length ? (
          <div className="hv-table-wrap">
            <table className="hv-table">
              <thead>
                <tr>
                  <th>Hospital</th>
                  <th>Location</th>
                  <th>Capacity &amp; Depts</th>
                  <th>Facilities</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredHospitals.map((h) => {
                  const status = h.status || (h.active ? 'approved' : 'pending');
                  return (
                    <tr key={h.id}>
                      <td>
                        <strong><Building2 size={14} className="hv-inline-icon" /> {h.name}</strong>
                        <small className="hv-cell-sub">{h.hospital_type || 'hospital'} {h.registration_number ? `· ${h.registration_number}` : ''}</small>
                      </td>
                      <td>
                        {h.city}{h.state ? `, ${h.state}` : ''}
                        <small className="hv-cell-sub">{h.latitude ? `${h.latitude.toFixed(3)}, ${h.longitude?.toFixed(3)}` : 'No pin set'}</small>
                      </td>
                      <td>
                        <span><Layers size={13} className="hv-inline-icon" /> {h.department_count ?? h.departments?.length ?? 0} depts · {h.doctor_count ?? 0} docs</span>
                        <small className="hv-cell-sub">{h.bed_available ?? 0}/{h.bed_total ?? 0} beds free</small>
                      </td>
                      <td>
                        <div className="hv-chip-row">
                          {(h.facilities || []).slice(0, 3).map((f) => <span key={f} className="hv-chip">{f}</span>)}
                        </div>
                      </td>
                      <td><StatusBadge status={status} /></td>
                      <td>
                        <div className="hv-action-row">
                          <button type="button" className="hv-icon-btn" title="Edit hospital" onClick={() => setEditHospital(h)}>
                            <Pencil size={14} />
                          </button>
                          {isSuperAdmin && status !== 'approved' && (
                            <button type="button" className="hv-btn hv-btn-xs hv-btn-teal" onClick={() => void handleHospitalAction(h.id, 'approve')}>
                              <CheckCircle2 size={13} /> Approve
                            </button>
                          )}
                          {isSuperAdmin && status === 'approved' && (
                            <button type="button" className="hv-btn hv-btn-xs hv-btn-amber" onClick={() => void handleHospitalAction(h.id, 'suspend')}>
                              <ShieldAlert size={13} /> Suspend
                            </button>
                          )}
                          {isSuperAdmin && status === 'pending' && (
                            <button type="button" className="hv-btn hv-btn-xs hv-btn-rose" onClick={() => void handleHospitalAction(h.id, 'reject')}>
                              <XCircle size={13} /> Reject
                            </button>
                          )}
                          {isSuperAdmin && (
                            <button type="button" className="hv-icon-btn" title="Archive hospital" onClick={() => void handleArchiveHospital(h.id)}>
                              <Trash2 size={14} />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="No matching hospitals" description="Add a hospital via the Onboarding Wizard or clear your search filter." />
        )}
      </article>

      <ModalDrawer open={Boolean(editHospital)} title={`Edit Hospital — ${editHospital?.name || ''}`} onClose={() => setEditHospital(null)}>
        {editHospital && (
          <form onSubmit={submitHospitalEdit} className="hv-form-grid">
            <label>
              Hospital Name *
              <input required value={editHospital.name} onChange={(e) => setEditHospital({ ...editHospital, name: e.target.value })} />
            </label>
            <label>
              City *
              <input required value={editHospital.city} onChange={(e) => setEditHospital({ ...editHospital, city: e.target.value })} />
            </label>
            <label>
              Phone
              <input value={editHospital.phone || ''} onChange={(e) => setEditHospital({ ...editHospital, phone: e.target.value })} />
            </label>
            <label>
              Email
              <input type="email" value={editHospital.email || ''} onChange={(e) => setEditHospital({ ...editHospital, email: e.target.value })} />
            </label>
            <label className="hv-col-span-2">
              Street Address
              <input value={editHospital.address || ''} onChange={(e) => setEditHospital({ ...editHospital, address: e.target.value })} />
            </label>
            <label className="hv-checkbox">
              <input type="checkbox" checked={Boolean(editHospital.emergency_24x7)} onChange={(e) => setEditHospital({ ...editHospital, emergency_24x7: e.target.checked })} />
              24x7 Emergency
            </label>
            <label className="hv-checkbox">
              <input type="checkbox" checked={Boolean(editHospital.icu_available)} onChange={(e) => setEditHospital({ ...editHospital, icu_available: e.target.checked })} />
              ICU Available
            </label>
            <div className="hv-col-span-2 hv-wizard-footer">
              <button type="submit" className="hv-btn hv-btn-primary">Save Hospital Updates</button>
            </div>
          </form>
        )}
      </ModalDrawer>
    </div>
  );
}
