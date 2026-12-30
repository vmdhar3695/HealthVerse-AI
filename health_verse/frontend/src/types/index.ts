export type UserRole = 'demo' | 'patient' | 'doctor' | 'admin';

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

export interface DocumentItem {
  id: string;
  name: string;
  extracted_labs?: Array<{ label: string; value: number; unit: string; page: number }>;
}

export interface FacilityItem {
  location?: { coordinates: [number, number] };
  properties?: { name?: string; cleaned_category?: string };
  distance_km?: number;
  estimated_road_km?: number;
  ranking_score?: number;
}

export interface QueueEntry {
  token: string;
  acuity: string;
  stage: string;
  status: string;
}

export interface QueueBoard {
  waiting_count: number;
  emergency_waiting: number;
  entries: QueueEntry[];
}

export interface ConsentRecord {
  id: string;
  patient_id: string;
  grantee_email: string;
  active: boolean;
}
