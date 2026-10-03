import {
  isAgglomerativeFramePayload,
  isAlgorithmCapability,
  isDBSCANFramePayload,
  isExperimentFrame,
  isExperimentSnapshotExport,
  isFuzzyCMeansFramePayload,
  isGMMFramePayload,
  isKMeansFramePayload,
  isRunExperimentResponse,
  isSpectralFramePayload,
  type AgglomerativeConfiguration,
  type AlgorithmCapability,
  type AlgorithmId,
  type DBSCANConfiguration,
  type ExperimentDataset,
  type ExperimentFrame,
  type ExperimentSnapshotExport,
  type FuzzyCMeansConfiguration,
  type GMMConfiguration,
  type KMeansConfiguration,
  type SpectralConfiguration,
} from "@clustering/contracts";
import { ApiError, csrfCookie, request } from "./account";

export class ExperimentApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

async function apiRequest(path: string, body?: object, idempotencyKey?: string): Promise<unknown> {
  try {
    return await request<unknown>(path, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? undefined : {
        "Idempotency-Key": idempotencyKey ?? crypto.randomUUID(),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    }, body !== undefined && Boolean(csrfCookie()));
  } catch (error) {
    if (error instanceof ApiError) throw new ExperimentApiError(error.status, error.code, error.message);
    throw error;
  }
}

function requireSnapshot(value: unknown): ExperimentSnapshotExport {
  if (!isExperimentSnapshotExport(value) || value.algorithm !== "kmeans" ||
      !value.frames.every((frame) => isKMeansFramePayload(frame.payload))) {
    throw new ExperimentApiError(0, "INVALID_RESPONSE", "实验服务返回了无法识别的快照。");
  }
  return value;
}

export type OtherAlgorithmId = Exclude<AlgorithmId, "kmeans">;
export type OtherAlgorithmConfiguration = DBSCANConfiguration | AgglomerativeConfiguration |
  GMMConfiguration | SpectralConfiguration | FuzzyCMeansConfiguration;

function validAlgorithmFrame(frame: ExperimentFrame, algorithm: AlgorithmId): boolean {
  if (frame.algorithm !== algorithm) return false;
  switch (algorithm) {
    case "kmeans": return isKMeansFramePayload(frame.payload);
    case "dbscan": return isDBSCANFramePayload(frame.payload);
    case "agglomerative": return isAgglomerativeFramePayload(frame.payload);
    case "gmm": return isGMMFramePayload(frame.payload);
    case "spectral": return isSpectralFramePayload(frame.payload);
    case "fuzzy_cmeans": return isFuzzyCMeansFramePayload(frame.payload);
  }
}

function requireAlgorithmSnapshot(value: unknown, algorithm: AlgorithmId): ExperimentSnapshotExport {
  if (!isExperimentSnapshotExport(value) || value.algorithm !== algorithm ||
    !value.frames.every((frame) => validAlgorithmFrame(frame, algorithm))) {
    throw new ExperimentApiError(0, "INVALID_RESPONSE", "算法实验快照与公共契约不一致。");
  }
  return value;
}

export async function getAlgorithmCapabilities(): Promise<AlgorithmCapability[]> {
  const response = await apiRequest("/algorithms");
  if (!response || typeof response !== "object" || !Array.isArray((response as { items?: unknown }).items)) {
    throw new ExperimentApiError(0, "INVALID_RESPONSE", "算法能力响应无效。");
  }
  const items = (response as { items: unknown[] }).items;
  if (!items.every(isAlgorithmCapability)) throw new ExperimentApiError(0, "INVALID_RESPONSE", "算法能力字段无效。");
  return items;
}

export function getAlgorithmExperiment(experimentId: string, algorithm: AlgorithmId): Promise<ExperimentSnapshotExport> {
  return apiRequest(`/experiments/${encodeURIComponent(experimentId)}`).then((value) => requireAlgorithmSnapshot(value, algorithm));
}

export function getAnyAlgorithmExperiment(experimentId: string): Promise<ExperimentSnapshotExport> {
  return apiRequest(`/experiments/${encodeURIComponent(experimentId)}`).then((value) => {
    if (!isExperimentSnapshotExport(value) ||
      !value.frames.every((frame) => validAlgorithmFrame(frame, value.algorithm))) {
      throw new ExperimentApiError(0, "INVALID_RESPONSE", "算法实验快照无效。");
    }
    return value;
  });
}

export interface InitializeAlgorithmInput {
  sessionId: string;
  dataset: ExperimentDataset;
  preprocessVersion: string;
  randomSeed: number;
  algorithm: OtherAlgorithmId;
  configuration: OtherAlgorithmConfiguration;
}

export function initializeAlgorithm(input: InitializeAlgorithmInput, idempotencyKey: string): Promise<ExperimentSnapshotExport> {
  return apiRequest("/experiments/initialize", input, idempotencyKey)
    .then((value) => requireAlgorithmSnapshot(value, input.algorithm));
}

export async function stepAlgorithm(experimentId: string, expectedVersion: number, algorithm: OtherAlgorithmId) {
  const value = await apiRequest("/experiments/step", { experimentId, expectedVersion });
  if (!value || typeof value !== "object") throw new ExperimentApiError(0, "INVALID_RESPONSE", "算法步骤响应无效。");
  const result = value as { version?: unknown; frame?: unknown };
  if (!Number.isInteger(result.version) || !isExperimentFrame(result.frame) ||
    !validAlgorithmFrame(result.frame, algorithm)) throw new ExperimentApiError(0, "INVALID_RESPONSE", "算法步骤帧无效。");
  return result as { version: number; frame: ExperimentFrame };
}

export async function runAlgorithm(experimentId: string, expectedVersion: number, algorithm: OtherAlgorithmId, maxFrames = 100) {
  const value = await apiRequest("/experiments/run", { experimentId, expectedVersion, maxFrames });
  if (!isRunExperimentResponse(value) || !value.frames.every((frame) => validAlgorithmFrame(frame, algorithm))) {
    throw new ExperimentApiError(0, "INVALID_RESPONSE", "算法运行帧无效。");
  }
  return value;
}

export async function resetAlgorithm(experimentId: string, expectedVersion: number, algorithm: OtherAlgorithmId) {
  const value = await apiRequest(`/experiments/${encodeURIComponent(experimentId)}/reset`, { experimentId, expectedVersion });
  if (!value || typeof value !== "object") throw new ExperimentApiError(0, "INVALID_RESPONSE", "算法重置响应无效。");
  const result = value as { version?: unknown; frame?: unknown };
  if (!Number.isInteger(result.version) || !isExperimentFrame(result.frame) ||
    !validAlgorithmFrame(result.frame, algorithm)) throw new ExperimentApiError(0, "INVALID_RESPONSE", "算法重置帧无效。");
  return result as { version: number; frame: ExperimentFrame };
}

function requireStep(value: unknown): { version: number; frame: ExperimentFrame } {
  if (!value || typeof value !== "object") {
    throw new ExperimentApiError(0, "INVALID_RESPONSE", "实验服务返回了无法识别的步骤。");
  }
  const result = value as Record<string, unknown>;
  if (typeof result.version !== "number" || !Number.isInteger(result.version) || result.version < 1 ||
      !isExperimentFrame(result.frame) ||
      !isKMeansFramePayload(result.frame.payload)) {
    throw new ExperimentApiError(0, "INVALID_RESPONSE", "实验服务返回了无法识别的步骤。");
  }
  return { version: result.version, frame: result.frame };
}

export function getExperiment(experimentId: string): Promise<ExperimentSnapshotExport> {
  return apiRequest(`/experiments/${encodeURIComponent(experimentId)}`).then(requireSnapshot);
}

export interface InitializeExperimentInput {
  sessionId: string;
  dataset: ExperimentDataset;
  preprocessVersion: string;
  randomSeed: number;
  configuration: KMeansConfiguration;
}

export function initializeExperiment(
  input: InitializeExperimentInput,
  idempotencyKey?: string,
): Promise<ExperimentSnapshotExport> {
  return apiRequest("/experiments/initialize", input, idempotencyKey).then(requireSnapshot);
}

export async function stepExperiment(experimentId: string, expectedVersion: number) {
  return requireStep(await apiRequest("/experiments/step", { experimentId, expectedVersion }));
}

export async function resetExperiment(experimentId: string, expectedVersion: number) {
  return requireStep(await apiRequest(`/experiments/${experimentId}/reset`, {
    experimentId,
    expectedVersion,
  }));
}

export async function runExperiment(experimentId: string, expectedVersion: number): Promise<{
  version: number;
  frames: ExperimentFrame[];
}> {
  const value = await apiRequest("/experiments/run", { experimentId, expectedVersion });
  if (!value || typeof value !== "object") {
    throw new ExperimentApiError(0, "INVALID_RESPONSE", "实验服务返回了无法识别的运行结果。");
  }
  const result = value as Record<string, unknown>;
  if (typeof result.version !== "number" || !Number.isInteger(result.version) || result.version < 1 ||
      !Array.isArray(result.frames) ||
      result.frames.length === 0 || !result.frames.every((frame) =>
        isExperimentFrame(frame) && isKMeansFramePayload(frame.payload))) {
    throw new ExperimentApiError(0, "INVALID_RESPONSE", "实验服务返回了无法识别的运行结果。");
  }
  return { version: result.version, frames: result.frames };
}
