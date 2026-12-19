export const AIRLINES = [
  "IndiGo",
  "Air India",
  "Air India Express",
  "SpiceJet",
  "Akasa",
  "Other",
] as const;

export type Airline = (typeof AIRLINES)[number];
export type Mode = "deadline" | "fallback";

export interface FallbackLeg {
  type: string;
  dep: string;
  arr: string;
  minutes_to_reach: number;
}

export interface VerdictRequest {
  airline: Airline;
  scheduled_dep: string;
  current_new_time: string;
  now?: string | null;
  mode: Mode;
  deadline?: string | null;
  flight_duration_min: number;
  fallback?: FallbackLeg | null;
  bags_checked: boolean;
}

export interface CurvePoint {
  t: string;
  p: number;
}

export interface FreeChoice {
  active: boolean;
  airline: string;
  rule: string;
  url: string | null;
}

export interface ConditionsSummary {
  obs_time: string;
  vis_m: number | null;
  age_min: number;
  stale: boolean;
}

export interface ConditionsResponse extends ConditionsSummary {
  raw_metar: string;
}

export interface VerdictResponse {
  verdict: "WAIT" | "LEAVE" | "DECIDE_BY";
  decide_by: string | null;
  p_in_time: number;
  target_time: string;
  why: string;
  n_mornings: number;
  low_confidence: boolean;
  curve: CurvePoint[];
  free_choice: FreeChoice;
  conditions: ConditionsSummary;
  model_version: string;
}

export interface ReplayStep {
  t: string;
  vis_m: number;
  airline_said: { time: string; reconstructed: boolean };
  we_said: { verdict: string; p_in_time: number; decide_by: string | null };
  reality: { departures_count: number; status: string };
}

export interface ReplayResponse {
  date: string;
  deep_link: string;
  steps: ReplayStep[];
}

export interface ProofResponse {
  n_mornings: number;
  winters: string[];
  method: string;
  calibration: {
    brier_score: number;
    reliability_bins: { predicted: number; observed: number; n: number }[];
  };
  buffer: {
    median_min: number;
    iqr_min: [number, number];
    leave_one_day_out_error_min: number;
  };
  benchmark: {
    mornings: number;
    rows: {
      date: string;
      ours_error_min: number;
      airline_latest_error_min: number;
      fixed_1100_error_min: number;
    }[];
  };
  limits: string[];
  ground_truth_source: string;
}

export interface HealthResponse {
  status: string;
  model_version: string;
  last_live_fetch: string;
  table_counts: Record<string, number>;
}
