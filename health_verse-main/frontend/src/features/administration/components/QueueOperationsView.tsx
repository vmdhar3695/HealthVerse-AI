import {
  Activity,
  AlertTriangle,
  BedDouble,
  CheckCircle2,
  DoorOpen,
  Megaphone,
  Pencil,
  Play,
  Plus,
  SkipForward,
  Trash2,
  Wrench,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import HospitalPanel from '../../hospital/HospitalPanel';
import type {
  AdminCall,
  BedRecord,
  DepartmentRecord,
  DoctorRecord,
  EquipmentRecord,
  HospitalRecord,
  OperationalPatientRecord,
  QueueEntryRecord,
  RoomRecord,
  WardRecord,
} from '../types';
import { EmptyState, KpiCard, LoadingSection, ModalDrawer, StatusBadge } from './AdminUI';

export function QueueOperationsView({
  mode,
  call,
  isSuperAdmin,
  selectedHospitalId,
  hospitals,
}: {
  mode: 'queue-live' | 'operations-wards' | 'operations-rooms' | 'operations-equipment' | 'operations-simpy';
  call: AdminCall;
  isSuperAdmin: boolean;
  selectedHospitalId: string;
  hospitals: HospitalRecord[];
}) {
  const [loading, setLoading] = useState(true);
  const [queueData, setQueueData] = useState<{
    waiting_count: number;
    emergency_waiting: number;
    in_consultation_count: number;
    completed_count: number;
    avg_estimated_wait_min: number;
    entries: QueueEntryRecord[];
  } | null>(null);
  const [departments, setDepartments] = useState<DepartmentRecord[]>([]);
  const [doctors, setDoctors] = useState<DoctorRecord[]>([]);
  const [patients, setPatients] = useState<OperationalPatientRecord[]>([]);
  const [wards, setWards] = useState<WardRecord[]>([]);
  const [beds, setBeds] = useState<BedRecord[]>([]);
  const [rooms, setRooms] = useState<RoomRecord[]>([]);
  const [equipment, setEquipment] = useState<EquipmentRecord[]>([]);
  const [deptFilter, setDeptFilter] = useState('all');
  const [notice, setNotice] = useState('');

  // Quick walk-in form
  const [targetHid, setTargetHid] = useState(selectedHospitalId || hospitals[0]?.id || '');
  const [walkName, setWalkName] = useState('');
  const [walkDept, setWalkDept] = useState('');
  const [walkDocId, setWalkDocId] = useState('');
  const [walkAcuity, setWalkAcuity] = useState<'normal' | 'urgent' | 'emergency'>('normal');

  // Ward / Bed / Room / Equipment modal states
  const [wardModal, setWardModal] = useState(false);
  const [wardName, setWardName] = useState('');
  const [wardType, setWardType] = useState('general');
  const [wardFloor, setWardFloor] = useState('2nd Floor');
  const [wardBeds, setWardBeds] = useState(6);

  const [bedModal, setBedModal] = useState(false);
  const [bedWardId, setBedWardId] = useState('');
  const [bedNumber, setBedNumber] = useState('');

  const [roomModal, setRoomModal] = useState(false);
  const [editingRoom, setEditingRoom] = useState<RoomRecord | null>(null);
  const [roomNo, setRoomNo] = useState('');
  const [roomType, setRoomType] = useState('consultation');
  const [roomDept, setRoomDept] = useState('');

  const [eqModal, setEqModal] = useState(false);
  const [editingEq, setEditingEq] = useState<EquipmentRecord | null>(null);
  const [eqName, setEqName] = useState('');
  const [eqCat, setEqCat] = useState('Monitoring');
  const [eqSerial, setEqSerial] = useState('');
  const [eqDept, setEqDept] = useState('');

  const scopeParam = selectedHospitalId ? `?hospital_id=${encodeURIComponent(selectedHospitalId)}` : '';

  useEffect(() => {
    setTargetHid((prev) => selectedHospitalId || prev || hospitals[0]?.id || '');
  }, [selectedHospitalId, hospitals]);

  async function refresh() {
    setLoading(true);
    const depts = await call<DepartmentRecord[]>(`/admin/departments${scopeParam}`);
    if (depts) {
      setDepartments(depts);
      if (!walkDept && depts[0]) setWalkDept(depts[0].name);
      if (!roomDept && depts[0]) setRoomDept(depts[0].name);
      if (!eqDept && depts[0]) setEqDept(depts[0].name);
    }

    if (mode === 'queue-live') {
      const [q, docs, pts] = await Promise.all([
        call<typeof queueData>(`/admin/queues/live${scopeParam}`),
        call<DoctorRecord[]>(`/admin/doctors${scopeParam}`),
        call<OperationalPatientRecord[]>(`/admin/patients${scopeParam}`),
      ]);
      if (q) setQueueData(q);
      if (docs) setDoctors(docs);
      if (pts) setPatients(pts);
    } else if (mode === 'operations-wards') {
      const [w, b] = await Promise.all([
        call<WardRecord[]>(`/admin/wards${scopeParam}`),
        call<BedRecord[]>(`/admin/beds${scopeParam}`),
      ]);
      if (w) {
        setWards(w);
        if (!bedWardId && w[0]) setBedWardId(w[0].id);
      }
      if (b) setBeds(b);
    } else if (mode === 'operations-rooms') {
      const r = await call<RoomRecord[]>(`/admin/rooms${scopeParam}`);
      if (r) setRooms(r);
    } else if (mode === 'operations-equipment') {
      const eq = await call<EquipmentRecord[]>(`/admin/equipment${scopeParam}`);
      if (eq) setEquipment(eq);
    }
    setLoading(false);
  }

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, scopeParam]);

  const deptNames = Array.from(new Set([...departments.filter((d) => d.status === 'active').map((d) => d.name), 'General Medicine', 'Emergency', 'ICU']));
  const filteredWalkDocs = doctors.filter((d) => !walkDept || d.department_name === walkDept);

  async function issueWalkin(ev: React.FormEvent) {
    ev.preventDefault();
    const doc = doctors.find((d) => d.id === walkDocId);
    const res = await call<QueueEntryRecord>('/admin/queues/walk-in', {
      method: 'POST',
      body: {
        hospital_id: selectedHospitalId || targetHid || undefined,
        patient_name: walkName || 'Walk-in Patient',
        department: walkDept || 'General Medicine',
        doctor_id: walkDocId,
        doctor_name: doc?.full_name || '',
        acuity: walkAcuity,
      },
    });
    if (res) {
      setWalkName('');
      setNotice(`Issued ${res.token} (${res.acuity}) — est. wait ~${res.estimated_wait_min} min.`);
      await refresh();
    }
  }

  async function queueAction(action: string, payload: { id?: string; department?: string; acuity?: string }) {
    const res = await call<QueueEntryRecord>(`/admin/queues/${action}`, {
      method: 'PATCH',
      body: {
        hospital_id: selectedHospitalId || undefined,
        ...payload,
      },
    });
    if (res) {
      setNotice(`Queue token ${res.token} updated -> ${res.status}.`);
      await refresh();
    }
  }

  async function cycleBedStatus(bed: BedRecord) {
    const order: BedRecord['status'][] = ['available', 'occupied', 'cleaning', 'maintenance'];
    const next = order[(order.indexOf(bed.status) + 1) % order.length];
    const res = await call(`/admin/beds/${bed.id}/status`, {
      method: 'PATCH',
      body: { status: next, occupant_ref: next === 'occupied' ? 'ADMITTED' : '' },
    });
    if (res) await refresh();
  }

  async function submitWard(ev: React.FormEvent) {
    ev.preventDefault();
    const res = await call('/admin/wards', {
      method: 'POST',
      body: {
        hospital_id: selectedHospitalId || targetHid || undefined,
        name: wardName,
        ward_type: wardType,
        floor: wardFloor,
        capacity: wardBeds,
        initial_beds: wardBeds,
      },
    });
    if (res) {
      setWardModal(false);
      setWardName('');
      setNotice(`Provisioned ward "${wardName}" with ${wardBeds} beds.`);
      await refresh();
    }
  }

  async function submitBed(ev: React.FormEvent) {
    ev.preventDefault();
    const res = await call('/admin/beds', {
      method: 'POST',
      body: { hospital_id: selectedHospitalId || targetHid || undefined, ward_id: bedWardId, bed_number: bedNumber },
    });
    if (res) {
      setBedModal(false);
      setBedNumber('');
      await refresh();
    }
  }

  async function deleteWard(w: WardRecord) {
    const res = await call(`/admin/wards/${w.id}`, { method: 'DELETE' });
    if (res) {
      setNotice(`Deleted ward "${w.name}".`);
      await refresh();
    }
  }

  async function submitRoom(ev: React.FormEvent) {
    ev.preventDefault();
    if (editingRoom) {
      const res = await call(`/admin/rooms/${editingRoom.id}`, {
        method: 'PATCH',
        body: { room_number: roomNo, room_type: roomType, department: roomDept },
      });
      if (res) {
        setRoomModal(false);
        setNotice(`Updated room ${roomNo}.`);
        await refresh();
      }
      return;
    }

    const res = await call('/admin/rooms', {
      method: 'POST',
      body: {
        hospital_id: selectedHospitalId || targetHid || undefined,
        room_number: roomNo,
        room_type: roomType,
        department: roomDept || 'General',
      },
    });
    if (res) {
      setRoomModal(false);
      setRoomNo('');
      setNotice(`Added room ${roomNo}.`);
      await refresh();
    }
  }

  async function deleteRoom(r: RoomRecord) {
    const res = await call(`/admin/rooms/${r.id}`, { method: 'DELETE' });
    if (res) await refresh();
  }

  async function submitEquipment(ev: React.FormEvent) {
    ev.preventDefault();
    if (editingEq) {
      const res = await call(`/admin/equipment/${editingEq.id}`, {
        method: 'PATCH',
        body: { name: eqName, category: eqCat, serial_number: eqSerial, department: eqDept },
      });
      if (res) {
        setEqModal(false);
        setNotice(`Updated equipment "${eqName}".`);
        await refresh();
      }
      return;
    }

    const res = await call('/admin/equipment', {
      method: 'POST',
      body: {
        hospital_id: selectedHospitalId || targetHid || undefined,
        name: eqName,
        category: eqCat,
        serial_number: eqSerial,
        department: eqDept || 'ICU',
      },
    });
    if (res) {
      setEqModal(false);
      setEqName('');
      setEqSerial('');
      setNotice(`Registered equipment "${eqName}".`);
      await refresh();
    }
  }

  async function deleteEquipment(eq: EquipmentRecord) {
    const res = await call(`/admin/equipment/${eq.id}`, { method: 'DELETE' });
    if (res) await refresh();
  }

  if (mode === 'operations-simpy') {
    return <HospitalPanel busy={false} call={call} onResult={() => undefined} />;
  }

  if (loading) {
    return <LoadingSection variant={mode === 'operations-wards' ? 'grid' : 'table'} label="Loading real-time operations..." />;
  }

  if (mode === 'operations-wards') {
    return (
      <div className="hv-stack-md">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Wards &amp; Real-Time Bed Grid</h3>
              <p>Click any bed tile to cycle status between Available, Occupied, Cleaning, and Maintenance.</p>
            </div>
            <div className="hv-toolbar">
              {wards.length > 0 && (
                <button type="button" className="hv-btn hv-btn-secondary" onClick={() => setBedModal(true)}>
                  <Plus size={15} /> Add Bed
                </button>
              )}
              <button type="button" className="hv-btn hv-btn-primary" onClick={() => setWardModal(true)} disabled={!hospitals.length}>
                <Plus size={16} /> Create Ward &amp; Beds
              </button>
            </div>
          </div>
          {notice && <div className="hv-banner-ok">{notice}</div>}
          {wards.length ? (
            <div className="hv-ward-summary-grid">
              {wards.map((w) => (
                <div key={w.id} className="hv-ward-summary">
                  <div className="hv-role-card-head">
                    <strong>{w.name}</strong>
                    <button type="button" className="hv-icon-btn" title="Delete ward" onClick={() => void deleteWard(w)}>
                      <Trash2 size={13} />
                    </button>
                  </div>
                  <small>{w.ward_type.toUpperCase()} · {w.floor}</small>
                  <div className="hv-ward-counts">
                    <span>{w.beds_available ?? 0} free</span>
                    <span>{w.beds_occupied ?? 0} occupied</span>
                    <span>{w.beds_total ?? 0} total</span>
                  </div>
                </div>
              ))}
            </div>
          ) : null}

          {beds.length ? (
            <div className="hv-bed-grid">
              {beds.map((b) => (
                <button key={b.id} type="button" className={`hv-bed-tile hv-bed-${b.status}`} onClick={() => void cycleBedStatus(b)}>
                  <div className="hv-bed-top">
                    <BedDouble size={16} />
                    <strong>{b.bed_number}</strong>
                  </div>
                  <small>{b.ward_name || b.bed_type}</small>
                  <StatusBadge status={b.status} />
                </button>
              ))}
            </div>
          ) : (
            <EmptyState
              title="No wards or beds created"
              description={hospitals.length ? 'Create a ward and auto-generate numbered ICU, general, or emergency beds.' : 'Create a hospital first to manage wards.'}
              actionLabel={hospitals.length ? 'Create Ward' : undefined}
              onAction={() => setWardModal(true)}
            />
          )}
        </article>

        <ModalDrawer open={wardModal} title="Create Ward &amp; Generate Beds" onClose={() => setWardModal(false)}>
          <form onSubmit={submitWard} className="hv-form-grid">
            {(isSuperAdmin || hospitals.length > 1) && !selectedHospitalId && (
              <label className="hv-col-span-2">
                Hospital *
                <select value={targetHid} onChange={(e) => setTargetHid(e.target.value)} required>
                  {hospitals.map((h) => <option key={h.id} value={h.id}>{h.name}</option>)}
                </select>
              </label>
            )}
            <label>
              Ward Name *
              <input required value={wardName} onChange={(e) => setWardName(e.target.value)} placeholder="e.g. ICU North" />
            </label>
            <label>
              Ward Type
              <select value={wardType} onChange={(e) => setWardType(e.target.value)}>
                <option value="general">General</option>
                <option value="icu">ICU</option>
                <option value="emergency">Emergency</option>
                <option value="maternity">Maternity</option>
                <option value="pediatric">Pediatric</option>
              </select>
            </label>
            <label>
              Floor
              <input value={wardFloor} onChange={(e) => setWardFloor(e.target.value)} />
            </label>
            <label>
              Initial Beds (auto-numbered)
              <input type="number" min={1} max={40} value={wardBeds} onChange={(e) => setWardBeds(Number(e.target.value))} />
            </label>
            <div className="hv-col-span-2 hv-wizard-footer">
              <button type="submit" className="hv-btn hv-btn-primary">Provision Ward &amp; Beds</button>
            </div>
          </form>
        </ModalDrawer>

        <ModalDrawer open={bedModal} title="Add Individual Bed to Ward" onClose={() => setBedModal(false)}>
          <form onSubmit={submitBed} className="hv-form-grid">
            <label className="hv-col-span-2">
              Ward *
              <select value={bedWardId} onChange={(e) => setBedWardId(e.target.value)} required>
                {wards.map((w) => <option key={w.id} value={w.id}>{w.name} ({w.ward_type})</option>)}
              </select>
            </label>
            <label className="hv-col-span-2">
              Bed Number *
              <input required value={bedNumber} onChange={(e) => setBedNumber(e.target.value)} placeholder="e.g. ICU-09" />
            </label>
            <div className="hv-col-span-2 hv-wizard-footer">
              <button type="submit" className="hv-btn hv-btn-primary">Add Bed</button>
            </div>
          </form>
        </ModalDrawer>
      </div>
    );
  }

  if (mode === 'operations-rooms') {
    return (
      <div className="hv-stack-md">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Consultation Rooms &amp; Operation Theatres</h3>
              <p>Assigned rooms automatically populate Doctor Schedule room dropdowns.</p>
            </div>
            <button
              type="button"
              className="hv-btn hv-btn-primary"
              disabled={!hospitals.length}
              onClick={() => {
                setEditingRoom(null);
                setRoomNo('');
                setRoomType('consultation');
                setRoomDept(deptNames[0] || 'General Medicine');
                setRoomModal(true);
              }}
            >
              <Plus size={16} /> Add Room
            </button>
          </div>
          {notice && <div className="hv-banner-ok">{notice}</div>}
          {rooms.length ? (
            <div className="hv-table-wrap">
              <table className="hv-table">
                <thead>
                  <tr><th>Room</th><th>Type</th><th>Department</th><th>Status</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {rooms.map((r) => (
                    <tr key={r.id}>
                      <td><strong><DoorOpen size={14} className="hv-inline-icon" /> {r.room_number}</strong></td>
                      <td>{r.room_type}</td>
                      <td>{r.department}</td>
                      <td><StatusBadge status={r.status} /></td>
                      <td>
                        <div className="hv-action-row">
                          <button
                            type="button"
                            className="hv-icon-btn"
                            title="Edit room"
                            onClick={() => {
                              setEditingRoom(r);
                              setRoomNo(r.room_number);
                              setRoomType(r.room_type);
                              setRoomDept(r.department);
                              setRoomModal(true);
                            }}
                          >
                            <Pencil size={14} />
                          </button>
                          <button type="button" className="hv-icon-btn" title="Delete room" onClick={() => void deleteRoom(r)}>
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
              title="No rooms mapped yet"
              description={hospitals.length ? 'Add OPD consultation rooms, triage bays, or operation theatres.' : 'Create a hospital first to manage rooms.'}
              actionLabel={hospitals.length ? 'Add Room' : undefined}
              onAction={() => setRoomModal(true)}
            />
          )}
        </article>
        <ModalDrawer open={roomModal} title={editingRoom ? `Edit Room — ${editingRoom.room_number}` : 'Add Clinical Room'} onClose={() => setRoomModal(false)}>
          <form onSubmit={submitRoom} className="hv-form-grid">
            {!editingRoom && (isSuperAdmin || hospitals.length > 1) && !selectedHospitalId && (
              <label className="hv-col-span-2">
                Hospital
                <select value={targetHid} onChange={(e) => setTargetHid(e.target.value)}>
                  {hospitals.map((h) => <option key={h.id} value={h.id}>{h.name}</option>)}
                </select>
              </label>
            )}
            <label>Room Number * <input required value={roomNo} onChange={(e) => setRoomNo(e.target.value)} placeholder="OPD-204" /></label>
            <label>Room Type
              <select value={roomType} onChange={(e) => setRoomType(e.target.value)}>
                <option value="consultation">Consultation</option>
                <option value="triage">Triage</option>
                <option value="diagnostic">Diagnostics</option>
                <option value="ot">Operation Theatre</option>
              </select>
            </label>
            <label className="hv-col-span-2">
              Department *
              <select value={roomDept} onChange={(e) => setRoomDept(e.target.value)} required>
                {deptNames.map((dn) => (
                  <option key={dn} value={dn}>{dn}</option>
                ))}
              </select>
            </label>
            <div className="hv-col-span-2 hv-wizard-footer"><button type="submit" className="hv-btn hv-btn-primary">{editingRoom ? 'Save Room Updates' : 'Save Room'}</button></div>
          </form>
        </ModalDrawer>
      </div>
    );
  }

  if (mode === 'operations-equipment') {
    return (
      <div className="hv-stack-md">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Biomedical Equipment &amp; Maintenance</h3>
              <p>Create, edit, monitor status, or remove ventilators, ECG, X-ray, and lab analyzers.</p>
            </div>
            <button
              type="button"
              className="hv-btn hv-btn-primary"
              disabled={!hospitals.length}
              onClick={() => {
                setEditingEq(null);
                setEqName('');
                setEqSerial('');
                setEqDept(deptNames[0] || 'ICU');
                setEqModal(true);
              }}
            >
              <Plus size={16} /> Register Equipment
            </button>
          </div>
          {notice && <div className="hv-banner-ok">{notice}</div>}
          {equipment.length ? (
            <div className="hv-table-wrap">
              <table className="hv-table">
                <thead>
                  <tr><th>Device</th><th>Category</th><th>Serial</th><th>Department</th><th>Status</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {equipment.map((eq) => (
                    <tr key={eq.id}>
                      <td><strong><Wrench size={14} className="hv-inline-icon" /> {eq.name}</strong></td>
                      <td>{eq.category}</td>
                      <td><code>{eq.serial_number || 'N/A'}</code></td>
                      <td>{eq.department}</td>
                      <td><StatusBadge status={eq.status} /></td>
                      <td>
                        <div className="hv-action-row">
                          <button
                            type="button"
                            className="hv-icon-btn"
                            title="Edit equipment"
                            onClick={() => {
                              setEditingEq(eq);
                              setEqName(eq.name);
                              setEqCat(eq.category);
                              setEqSerial(eq.serial_number || '');
                              setEqDept(eq.department);
                              setEqModal(true);
                            }}
                          >
                            <Pencil size={14} />
                          </button>
                          <button
                            type="button"
                            className="hv-btn hv-btn-xs hv-btn-secondary"
                            onClick={async () => {
                              const next = eq.status === 'operational' ? 'maintenance' : 'operational';
                              await call(`/admin/equipment/${eq.id}/status`, { method: 'PATCH', body: { status: next } });
                              await refresh();
                            }}
                          >
                            Toggle Status
                          </button>
                          <button type="button" className="hv-icon-btn" title="Delete equipment" onClick={() => void deleteEquipment(eq)}>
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
              title="No medical equipment registered"
              description={hospitals.length ? 'Add ventilators, imaging scanners, and monitoring devices.' : 'Create a hospital first to track equipment.'}
              actionLabel={hospitals.length ? 'Register Equipment' : undefined}
              onAction={() => setEqModal(true)}
            />
          )}
        </article>
        <ModalDrawer open={eqModal} title={editingEq ? `Edit Equipment — ${editingEq.name}` : 'Register Medical Equipment'} onClose={() => setEqModal(false)}>
          <form onSubmit={submitEquipment} className="hv-form-grid">
            {!editingEq && (isSuperAdmin || hospitals.length > 1) && !selectedHospitalId && (
              <label className="hv-col-span-2">
                Hospital
                <select value={targetHid} onChange={(e) => setTargetHid(e.target.value)}>
                  {hospitals.map((h) => <option key={h.id} value={h.id}>{h.name}</option>)}
                </select>
              </label>
            )}
            <label>Equipment Name * <input required value={eqName} onChange={(e) => setEqName(e.target.value)} placeholder="e.g. Philips Multipara Monitor" /></label>
            <label>Category <input value={eqCat} onChange={(e) => setEqCat(e.target.value)} /></label>
            <label>Serial Number <input value={eqSerial} onChange={(e) => setEqSerial(e.target.value)} placeholder="SN-9021" /></label>
            <label>
              Department *
              <select value={eqDept} onChange={(e) => setEqDept(e.target.value)} required>
                {deptNames.map((dn) => (
                  <option key={dn} value={dn}>{dn}</option>
                ))}
              </select>
            </label>
            <div className="hv-col-span-2 hv-wizard-footer"><button type="submit" className="hv-btn hv-btn-primary">{editingEq ? 'Save Equipment Updates' : 'Register Device'}</button></div>
          </form>
        </ModalDrawer>
      </div>
    );
  }

  const allEntries = queueData?.entries || [];
  const waitingEntries = allEntries.filter((e) => e.status === 'waiting' && (deptFilter === 'all' || e.department === deptFilter));
  const activeConsults = allEntries.filter((e) => ['called', 'in_consultation'].includes(e.status));
  const queueDepartments = Array.from(new Set([...deptNames, ...allEntries.map((e) => e.department)]));

  return (
    <div className="hv-stack-md">
      <div className="hv-kpi-grid">
        <KpiCard label="Patients Waiting" value={queueData?.waiting_count ?? 0} icon={Activity} tone="blue" />
        <KpiCard label="Emergency Triage" value={queueData?.emergency_waiting ?? 0} icon={AlertTriangle} tone="rose" />
        <KpiCard label="In Consultation" value={queueData?.in_consultation_count ?? 0} icon={Megaphone} tone="teal" />
        <KpiCard label="Est. Avg Wait" value={`${queueData?.avg_estimated_wait_min ?? 0} min`} hint="Powered by hospital.joblib ML model" icon={CheckCircle2} tone="amber" />
      </div>

      {notice && <div className="hv-banner-ok">{notice}</div>}

      <div className="hv-two-col">
        <article className="hv-card">
          <div className="hv-card-head">
            <div>
              <h3>Live Priority Queue</h3>
              <p>Emergency &amp; urgent cases automatically prioritize ahead of routine visits.</p>
            </div>
            <div className="hv-toolbar">
              <select value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)}>
                <option value="all">All departments</option>
                {queueDepartments.map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
              <button
                type="button"
                className="hv-btn hv-btn-teal"
                disabled={!waitingEntries.length}
                onClick={() => void queueAction('call-next', { department: deptFilter })}
              >
                <Megaphone size={15} /> Call Next
              </button>
            </div>
          </div>

          {waitingEntries.length ? (
            <div className="hv-queue-list">
              {waitingEntries.map((q) => (
                <div key={q.id} className={`hv-queue-card hv-acuity-${q.acuity}`}>
                  <div className="hv-queue-left">
                    <span className="hv-token-badge">{q.token}</span>
                    <div>
                      <strong>{q.patient_name || 'Patient'}</strong>
                      <small>{q.department} · {q.doctor_name || 'OPD Desk'}</small>
                    </div>
                  </div>
                  <div className="hv-queue-right">
                    <span className="hv-wait-chip">~{q.estimated_wait_min} min</span>
                    <StatusBadge status={q.acuity} />
                    {q.acuity !== 'emergency' && (
                      <button type="button" className="hv-btn hv-btn-xs hv-btn-rose" onClick={() => void queueAction('priority', { id: q.id, acuity: 'emergency' })}>
                        Escalate
                      </button>
                    )}
                    <button type="button" className="hv-btn hv-btn-xs hv-btn-primary" onClick={() => void queueAction('start', { id: q.id })}>
                      <Play size={12} /> Start
                    </button>
                    <button type="button" className="hv-btn hv-btn-xs hv-btn-secondary" onClick={() => void queueAction('skip', { id: q.id })}>
                      <SkipForward size={12} /> Skip
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title="No patients waiting" description="Issue a walk-in token on the right or check in a booked appointment." />
          )}
        </article>

        <div className="hv-stack-md">
          <article className="hv-card">
            <div className="hv-card-head">
              <div>
                <h3>Issue Walk-in Queue Token</h3>
                <p>Select Department, optional Doctor &amp; Patient + ML wait-time estimate</p>
              </div>
            </div>
            <form onSubmit={issueWalkin} className="hv-form-grid">
              {(isSuperAdmin || hospitals.length > 1) && !selectedHospitalId && (
                <label className="hv-col-span-2">
                  Hospital *
                  <select value={targetHid} onChange={(e) => setTargetHid(e.target.value)} required>
                    {hospitals.map((h) => <option key={h.id} value={h.id}>{h.name}</option>)}
                  </select>
                </label>
              )}
              {patients.length > 0 && (
                <label className="hv-col-span-2">
                  Registered Patient (optional quick-fill)
                  <select
                    onChange={(e) => {
                      const found = patients.find((p) => p.patient_id === e.target.value);
                      if (found) setWalkName(found.full_name);
                    }}
                  >
                    <option value="">-- Type Walk-in Name Below --</option>
                    {patients.map((p) => (
                      <option key={p.id} value={p.patient_id}>{p.patient_code} — {p.full_name}</option>
                    ))}
                  </select>
                </label>
              )}
              <label>
                Patient Label *
                <input required value={walkName} onChange={(e) => setWalkName(e.target.value)} placeholder="Walk-in Patient Name" />
              </label>
              <label>
                Department *
                <select value={walkDept} onChange={(e) => { setWalkDept(e.target.value); setWalkDocId(''); }} required>
                  {deptNames.map((dn) => (
                    <option key={dn} value={dn}>{dn}</option>
                  ))}
                </select>
              </label>
              <label>
                Assign Physician (optional)
                <select value={walkDocId} onChange={(e) => setWalkDocId(e.target.value)}>
                  <option value="">Next Available Physician</option>
                  {filteredWalkDocs.map((d) => (
                    <option key={d.id} value={d.id}>{d.full_name}</option>
                  ))}
                </select>
              </label>
              <label>
                Triage Acuity
                <select value={walkAcuity} onChange={(e) => setWalkAcuity(e.target.value as typeof walkAcuity)}>
                  <option value="normal">Normal OPD</option>
                  <option value="urgent">Urgent Priority</option>
                  <option value="emergency">Emergency (Immediate Fast-Track)</option>
                </select>
              </label>
              <div className="hv-col-span-2">
                <button type="submit" className="hv-btn hv-btn-primary" disabled={!hospitals.length}>Generate Queue Token</button>
              </div>
            </form>
          </article>

          <article className="hv-card">
            <div className="hv-card-head">
              <div>
                <h3>Currently Called / In Consultation</h3>
                <p>Active consultation rooms</p>
              </div>
            </div>
            {activeConsults.length ? (
              <div className="hv-queue-list">
                {activeConsults.map((q) => (
                  <div key={q.id} className="hv-queue-card">
                    <div className="hv-queue-left">
                      <span className="hv-token-badge">{q.token}</span>
                      <div>
                        <strong>{q.patient_name || 'Patient'}</strong>
                        <small>{q.department}</small>
                      </div>
                    </div>
                    <div className="hv-queue-right">
                      <StatusBadge status={q.status} />
                      {q.status === 'called' && (
                        <button type="button" className="hv-btn hv-btn-xs hv-btn-primary" onClick={() => void queueAction('start', { id: q.id })}>
                          Begin Visit
                        </button>
                      )}
                      <button type="button" className="hv-btn hv-btn-xs hv-btn-teal" onClick={() => void queueAction('complete', { id: q.id })}>
                        Complete
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="hv-muted">Click &ldquo;Call Next&rdquo; to bring the highest-priority patient into consultation.</p>
            )}
          </article>
        </div>
      </div>
    </div>
  );
}
