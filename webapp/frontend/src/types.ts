export type RiskLevel = "High" | "Medium" | "Low";
export type ChangeKind = "added" | "modified" | "removed";

export interface HealthResponse {
  status: string;
  prototype: boolean;
  repo_configured: boolean;
  repo_exists: boolean;
  base: string;
  llm_configured: boolean;
  llm_model: string | null;
}

export interface ApiRoute {
  method: string;
  path: string;
}

export interface CallerMatch {
  file: string;
  line: number;
  in: string;
  confidence: string;
}

export interface RiskInfo {
  level: RiskLevel;
  reason: string;
}

export interface ChangedFunction {
  id: string;
  name: string;
  file: string;
  kind: ChangeKind;
  start_line: number;
  end_line: number;
  is_test_file: boolean;
  routes: ApiRoute[];
  callers: CallerMatch[];
  test_callers: CallerMatch[];
  related_tests: string[];
  risk: RiskInfo;
}

export interface ImpactSummary {
  total: number;
  added: number;
  modified: number;
  removed: number;
  risk_high: number;
  risk_medium: number;
  risk_low: number;
  warnings: number;
}

export interface ImpactResponse {
  prototype: boolean;
  cached?: boolean;
  repo_name: string;
  base: string;
  summary: ImpactSummary;
  functions: ChangedFunction[];
  warnings: string[];
  limits: string[];
}

export interface ExplainResponse {
  function_id: string;
  function_name: string;
  label: string;
  model: string;
  cached?: boolean;
  risk_level: RiskLevel;
  risk_reason: string;
  risk_label_unchanged: boolean;
  explanation: string;
  suggested_tests: string[];
  sent_summary: {
    function_file: string;
    function_lines: string;
    snippet_truncated: boolean;
    direct_callers_sent: number;
    direct_callers_total: number;
  };
}
