export type UserRole = 'demo' | 'patient' | 'doctor' | 'admin' | 'super_admin';

export interface AuthSession {
  access_token: string;
  token_type: string;
  role: Exclude<UserRole, 'demo'>;
  email?: string;
  patient_id?: string | null;
}

export interface HealthStatus {
  status: string;
  mode?: string;
  database?: string;
  collections_count?: number;
  artifacts?: string[];
}

export interface PatientSummary {
  Id: string;
  GENDER: string;
  BIRTHDATE: string;
}

export interface ShapDriver {
  feature: string;
  value: number | null;
  contribution: number;
}

export interface RiskEstimate {
  probability_5y?: number;
  model?: string;
  calibration_ece?: number;
  validation_auroc?: number;
  ood_features?: string[];
  top_drivers?: ShapDriver[];
  status: string;
}

export interface TwinResponse {
  patient: string;
  version: string;
  as_of: string;
  state: Record<string, number | null>;
  risks: Record<string, RiskEstimate>;
  lifestyle_state?: {
    device: string;
    days_synced: number;
    mean_daily_steps: number;
    mean_sleep_hours: number;
    mean_resting_hr: number;
    latest_date: string;
  };
  notice: string;
}

export interface ForecastProjection {
  days_ahead: number;
  predicted: number;
  ci_low: number;
  ci_high: number;
}

export interface VitalForecast {
  status: string;
  test_mae?: number;
  history: { date: string; value: number }[];
  projections?: ForecastProjection[];
}

export interface SimulationResponse {
  simulation_id: string;
  mode: 'predictive' | 'causal';
  comparison: Record<
    string,
    {
      baseline_prob: number | null;
      scenario_prob: number | null;
      delta?: number | null;
      uncertainty_interval?: [number, number];
      status: string;
    }
  >;
  notice: string;
}

export interface ExtractedLab {
  label: string;
  code: string;
  value: number;
  unit: string;
  page: number;
  verified?: boolean;
}

export interface DocumentItem {
  id: string;
  name: string;
  labs_verified?: boolean;
  extracted_labs?: ExtractedLab[];
}

export interface FacilityItem {
  source_id?: string;
  location?: { coordinates: [number, number] };
  properties?: { name?: string; cleaned_category?: string; source_state_ut?: string; emergency?: string };
  distance_km?: number;
  estimated_road_km?: number;
  ranking_score?: number;
}

export interface QueueEntry {
  token: string;
  acuity: string;
  stage: string;
  status: string;
  estimated_stage_duration_min?: number;
}

export interface QueueBoard {
  waiting_count: number;
  emergency_waiting: number;
  entries: QueueEntry[];
}

export interface ConsentRecord {
  scope: string;
  expires_at?: string;
  id: string;
  patient_id: string;
  grantee_email: string;
  active: boolean;
}

export interface UserAccount {
  id: string;
  email: string;
  role: Exclude<UserRole, 'demo'>;
  full_name?: string;
  patient_id?: string | null;
}

export interface SuperAdminOverview {
  database: string;
  collections: Record<string, number>;
  users_by_role: Record<string, number>;
  manual_review_facilities: number;
  active_consents: number;
  denied_access_events: number;
  model_artifacts: string[];
  metrics_summary: Record<string, unknown>;
}
