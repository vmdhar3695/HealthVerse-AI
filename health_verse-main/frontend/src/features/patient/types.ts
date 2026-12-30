import type { RequestOptions } from '../../api/client';
import type { TwinResponse, VitalForecast } from '../../types';

export type PatientCall = <T = unknown>(path: string, opts?: RequestOptions) => Promise<T | null>;

export interface PatientProfileData {
  patient_id: string;
  patient_code: string;
  user_id: string;
  full_name: string;
  email: string;
  phone: string;
  date_of_birth: string;
  gender: string;
  address: string;
  blood_group: string;
  photo_url: string;
  emergency_contact: {
    name: string;
    relationship: string;
    phone: string;
  };
  notification_preferences?: Record<string, boolean>;
}

export interface PatientDashboardData {
  profile: PatientProfileData;
  stats: {
    total_reports: number;
    upcoming_appointments: number;
    active_prescriptions: number;
    consultations_count: number;
    healthtwin_ready: boolean;
    healthtwin_completeness_pct: number;
    follow_ups_count: number;
    unread_notifications: number;
  };
  upcoming_appointment: PatientAppointment | null;
  recent_reports: PatientRecord[];
  health_overview: {
    latest_measurements: Array<{
      code: string;
      label: string;
      value: number | string;
      unit: string;
      date: string;
      source: string;
    }>;
    conditions: Array<{ DESCRIPTION: string; START?: string; source?: string }>;
    allergies: string[];
    active_medications: Array<{ name: string; dosage?: string; frequency?: string }>;
    twin_last_updated?: string;
  };
  ai_insights: Array<{ title: string; detail: string; source: string; date: string }>;
}

export interface PatientHospital {
  id: string;
  name: string;
  city: string;
  state?: string;
  address?: string;
  phone?: string;
  email?: string;
  hospital_type?: string;
  latitude?: number | null;
  longitude?: number | null;
  distance_km?: number | null;
  doctors_count: number;
  specialisations: string[];
  doctors: Array<{
    id: string;
    full_name: string;
    specialization: string;
    department_name: string;
    verification_status?: string;
    consultation_fee?: number;
  }>;
  location?: { type: 'Point'; coordinates: [number, number] };
}

export interface PatientDoctor {
  id: string;
  user_id?: string;
  hospital_id: string;
  hospital_name: string;
  hospital_city: string;
  full_name: string;
  specialization: string;
  department_name: string;
  qualification?: string;
  experience_years?: number;
  consultation_fee?: number;
  verification_status?: string;
}

export interface PatientAppointment {
  id: string;
  reference?: string;
  hospital_id: string;
  hospital_name: string;
  doctor_id: string;
  doctor_name: string;
  specialization?: string;
  department: string;
  scheduled_at: string;
  appointment_type?: string;
  reason?: string;
  status: string;
  requested_time?: string;
}

export interface PatientRecord {
  id: string;
  name: string;
  category: string;
  report_date?: string;
  hospital_name?: string;
  description?: string;
  content_type?: string;
  ai_status: string;
  doctor_review_status: string;
  uploaded_by_role: string;
  uploaded_by_name?: string;
  uploaded_at: string;
  extracted_labs?: Array<{ name?: string; test?: string; value?: string | number; unit?: string; verified?: boolean }>;
}

export interface PatientPrescription {
  id: string;
  hospital_id?: string;
  doctor_name: string;
  doctor_qualification?: string;
  status: string;
  notes?: string;
  created_at: string;
  finalised_at?: string;
  medicines: Array<{
    name: string;
    dosage: string;
    frequency: string;
    duration: string;
    route?: string;
    instructions?: string;
  }>;
}

export interface PatientConsultation {
  id: string;
  doctor_name: string;
  hospital_id?: string;
  hospital_name?: string;
  chief_complaint?: string;
  diagnosis?: string;
  notes?: string;
  treatment_plan?: string;
  follow_up_notes?: string;
  created_at: string;
  finalised_at?: string;
}

export interface PatientTwinOverview {
  twin: TwinResponse;
  risks: Record<string, Record<string, unknown>>;
  completeness: {
    items: Array<{ item: string; available: boolean }>;
    available_count: number;
    total_count: number;
    completeness_pct: number;
  };
  lifestyle_profile: Record<string, unknown>;
}

export interface PatientTrendsResponse {
  period: string;
  forecasts: Record<string, VitalForecast>;
  notice?: string;
}
