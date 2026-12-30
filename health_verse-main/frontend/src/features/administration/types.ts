import type { RequestOptions } from '../../api/client';

export type AdminCall = <T = unknown>(path: string, opts?: RequestOptions) => Promise<T | null>;

export interface HospitalRecord {
  id: string;
  name: string;
  hospital_type?: string;
  registration_number?: string;
  email?: string;
  phone?: string;
  emergency_phone?: string;
  website?: string;
  address?: string;
  city: string;
  state?: string;
  pincode?: string;
  latitude?: number | null;
  longitude?: number | null;
  departments?: string[];
  facilities?: string[];
  emergency_24x7?: boolean;
  ambulance_available?: boolean;
  icu_available?: boolean;
  pharmacy_available?: boolean;
  lab_available?: boolean;
  admin_email?: string;
  status?: 'pending' | 'approved' | 'rejected' | 'suspended' | 'archived';
  active?: boolean;
  department_count?: number;
  doctor_count?: number;
  bed_total?: number;
  bed_available?: number;
  created_at?: string;
}

export interface DepartmentRecord {
  id: string;
  hospital_id: string;
  name: string;
  code: string;
  description?: string;
  head_doctor_id?: string;
  floor?: string;
  room_numbers?: string[];
  consultation_fee?: number;
  status: string;
  doctor_count?: number;
  queue_waiting?: number;
}

export interface DoctorRecord {
  id: string;
  user_id?: string | null;
  hospital_id: string;
  hospital_ids?: string[];
  full_name: string;
  email: string;
  phone?: string;
  specialization: string;
  department_id?: string;
  department_name: string;
  qualification?: string;
  experience_years?: number;
  license_number?: string;
  consultation_fee?: number;
  avg_consultation_min?: number;
  verification_status: 'pending' | 'verified' | 'rejected';
  email_verified?: boolean;
  invite_email_status?: string;
  status: 'active' | 'inactive' | 'on_leave';
}

export interface DoctorScheduleRecord {
  id: string;
  doctor_id: string;
  doctor_name: string;
  hospital_id: string;
  department_name: string;
  day_of_week: string;
  start_time: string;
  end_time: string;
  slot_duration_min: number;
  max_patients: number;
  room_number?: string;
  status: string;
  leave_dates?: string[];
}

export interface StaffRecord {
  id: string;
  hospital_id: string;
  full_name: string;
  email: string;
  phone?: string;
  role: string;
  department?: string;
  shift?: string;
  permissions?: string[];
  status: string;
}

export interface OperationalPatientRecord {
  id: string;
  patient_id: string;
  patient_code: string;
  hospital_id: string;
  full_name: string;
  age?: number;
  gender?: string;
  phone?: string;
  email?: string;
  blood_group?: string;
  emergency_contact_name?: string;
  emergency_contact_phone?: string;
  appointment_count?: number;
  status: string;
  created_at?: string;
}

export interface AppointmentRecord {
  id: string;
  hospital_id: string;
  doctor_id: string;
  doctor_name?: string;
  department: string;
  scheduled_at: string;
  patient_name?: string;
  patient_email?: string;
  reason?: string;
  status: string;
  reference?: string;
}

export interface QueueEntryRecord {
  id: string;
  token: string;
  hospital_id: string;
  department: string;
  doctor_id?: string;
  doctor_name?: string;
  patient_name?: string;
  acuity: 'emergency' | 'urgent' | 'normal';
  estimated_wait_min: number;
  status: string;
  source?: string;
  created_at?: string;
}

export interface WardRecord {
  id: string;
  hospital_id: string;
  name: string;
  ward_type: string;
  floor: string;
  capacity: number;
  beds_total?: number;
  beds_occupied?: number;
  beds_available?: number;
}

export interface BedRecord {
  id: string;
  hospital_id: string;
  ward_id: string;
  ward_name?: string;
  bed_number: string;
  bed_type: string;
  status: 'available' | 'occupied' | 'maintenance' | 'cleaning';
  occupant_ref?: string;
}

export interface RoomRecord {
  id: string;
  hospital_id: string;
  room_number: string;
  room_type: string;
  department: string;
  floor: string;
  status: string;
}

export interface EquipmentRecord {
  id: string;
  hospital_id: string;
  name: string;
  category: string;
  serial_number?: string;
  department: string;
  status: 'operational' | 'in_use' | 'maintenance' | 'offline';
  last_maintenance?: string;
}

export interface AdminAnalyticsOverview {
  scope_hospital_id: string | null;
  kpis: {
    hospitals_active: number;
    hospitals_pending: number;
    doctors_active: number;
    staff_active: number;
    appointments_total: number;
    queue_waiting: number;
    emergency_waiting: number;
    estimated_avg_wait_min: number;
    bed_total: number;
    bed_occupied: number;
    bed_occupancy_pct: number;
    patients_registered: number;
  };
  trend: { date: string; appointments: number; queue_tokens: number }[];
  appointment_statuses: Record<string, number>;
  department_load: { department: string; volume: number }[];
  simpy_preview?: {
    fifo?: { avg_wait_min: number; emergency_avg_wait_min: number; p95_wait_min: number };
    priority_triage?: { avg_wait_min: number; emergency_avg_wait_min: number; p95_wait_min: number };
    utilization_rho?: number;
  };
}
