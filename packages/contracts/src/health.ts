export type HealthStatus = "ok" | "ready";
export type PersistenceMode = "memory";

export interface HealthResponse {
  status: HealthStatus;
  service: string;
  version: string;
  mode: PersistenceMode;
  dependencies: Record<string, string>;
  trace_id: string;
}

export interface ApiErrorResponse {
  code: string;
  message: string;
  trace_id: string;
  details: Record<string, unknown>;
}
