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

/** Export boundary only; the complete experiment schema belongs to a later task. */
export interface ExperimentSnapshotExport {
  experiment_version: string;
  random_seed: number;
  algorithm: string;
  configuration: Record<string, unknown>;
  state: Record<string, unknown>;
}
