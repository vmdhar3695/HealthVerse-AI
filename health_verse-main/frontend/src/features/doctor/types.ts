export type DoctorCall = <T = unknown>(
  path: string,
  opts?: { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown; form?: boolean },
) => Promise<T | null>;

export interface DoctorProfile {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  phone?: string;
  gender?: string;
  specialization: string;
  qualification: string;
  license_number?: string;
  experience_years?: number;
  languages?: string[];
  bio?: string;
  photo_url?: string;
  department_name: string;
  verification_status: string;
  consultation_fee?: number;
  hospitals: { id: string; name: string; city: string }[];
  hospital_ids: string[];
  settings: {
    email_alerts?: boolean;
    queue_sound?: boolean;
    default_slot_min?: number;
    availability_status?: string;
  };
}

export interface DoctorAppointment {
  id: string;
  hospital_id: string;
  doctor_id: string;
  doctor_name?: string;
  department: string;
  scheduled_at: string;
  patient_id?: string;
  patient_name?: string;
  reason?: string;
  appointment_type?: string;
  status: string;
  reference?: string;
}

export interface DoctorPatientSummary {
  patient_id: string;
  patient_code: string;
  full_name: string;
  age?: number | null;
  gender?: string;
  contact?: string;
  last_visit?: string | null;
  next_appointment?: string | null;
  visit_count: number;
  report_count: number;
  has_consent: boolean;
  needs_follow_up: boolean;
  alerts: string[];
}

export interface DoctorQueueEntry {
  id: string;
  token: string;
  hospital_id: string;
  department: string;
  patient_name?: string;
  appointment_id?: string;
  acuity: 'emergency' | 'urgent' | 'normal';
  estimated_wait_min: number;
  status: string;
  created_at?: string;
}

export interface DoctorReport {
  id: string;
  patient: string;
  name: string;
  uploaded_at: string;
  labs_verified?: boolean;
  review_status?: string;
  extracted_labs?: { code?: string; label?: string; value?: string | number; unit?: string; page?: number; verified?: boolean }[];
  comments?: { id: string; doctor_email: string; text: string; created_at: string }[];
}

export interface DoctorConsultation {
  id: string;
  patient_id: string;
  doctor_name?: string;
  hospital_id?: string;
  appointment_id?: string;
  chief_complaint: string;
  symptoms: string[];
  vitals: Record<string, string | number>;
  examination: string;
  diagnosis: string[];
  treatment_plan: string;
  notes: string;
  addendums?: { id: string; note: string; reason: string; created_at: string }[];
  status: 'DRAFT' | 'FINALISED' | 'AMENDED';
  created_at: string;
  finalised_at?: string | null;
}

export interface DoctorPrescription {
  id: string;
  patient_id: string;
  patient_name?: string;
  consultation_id?: string;
  doctor_name?: string;
  medicines: {
    name: string;
    dosage: string;
    frequency: string;
    duration: string;
    route: string;
    instructions?: string;
  }[];
  notes?: string;
  status: 'DRAFT' | 'ACTIVE' | 'DISCONTINUED';
  created_at: string;
  finalised_at?: string | null;
}

export interface DoctorFollowUp {
  id: string;
  patient_id: string;
  patient_name?: string;
  consultation_id?: string;
  follow_up_date: string;
  reason: string;
  instructions?: string;
  priority: string;
  appointment_type: string;
  linked_appointment_id?: string;
  status: string;
  is_overdue?: boolean;
}
