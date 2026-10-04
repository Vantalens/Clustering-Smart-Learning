import {
  ALGORITHM_IDS,
  SCHEMA_VERSION,
  type AlgorithmId,
  type JsonObject,
  type SchemaVersion,
  hasOnlyKeys,
  hasUniqueStrings,
  isIntegerAtLeast,
  isJsonObject,
  isRecord,
  isStringArray,
  isUuid,
} from "./common";

export interface Point2D {
  id: string;
  x: number;
  y: number;
}

export interface ExperimentDataset {
  datasetVersion: string;
  points: Point2D[];
}

export interface ExperimentFrame<TPayload extends JsonObject = JsonObject> {
  schemaVersion: SchemaVersion;
  frameId: string;
  experimentId: string;
  experimentVersion: number;
  datasetVersion: string;
  preprocessVersion: string;
  algorithm: AlgorithmId;
  configuration: JsonObject;
  stepIndex: number;
  objectIds: string[];
  terminal: boolean;
  payload: TPayload;
}

export interface ExperimentSnapshotExport<TPayload extends JsonObject = JsonObject> {
  schemaVersion: SchemaVersion;
  experimentId: string;
  sessionId: string;
  version: number;
  dataset: ExperimentDataset;
  preprocessVersion: string;
  randomSeed: number;
  algorithm: AlgorithmId;
  configuration: JsonObject;
  frames: ExperimentFrame<TPayload>[];
}

export interface RunExperimentResponse<TPayload extends JsonObject = JsonObject> {
  version: number;
  frames: ExperimentFrame<TPayload>[];
  converged: boolean;
  terminationReason: string;
}

export function isRunExperimentResponse(value: unknown): value is RunExperimentResponse {
  if (!isRecord(value) || !hasOnlyKeys(value, ["version", "frames", "converged", "terminationReason"]) ||
    !isIntegerAtLeast(value.version, 1) || !Array.isArray(value.frames) || value.frames.length === 0 ||
    !value.frames.every(isExperimentFrame) || typeof value.converged !== "boolean" ||
    typeof value.terminationReason !== "string") return false;
  const lastFrame = value.frames[value.frames.length - 1] as ExperimentFrame;
  return value.converged ? lastFrame.terminal && value.terminationReason !== "frame_limit" :
    !lastFrame.terminal && value.terminationReason === "frame_limit";
}

export type KMeansInitialization = "random" | "kmeans++" | "manual";

export interface KMeansConfiguration {
  k: number;
  initialization: KMeansInitialization;
  maxIterations: number;
  tolerance: number;
  initialCenters?: Point2D[];
}

export interface KMeansCenter {
  id: string;
  x: number;
  y: number;
  sourcePointId: string | null;
}

export interface KMeansDistance {
  centerId: string;
  squaredDistance: number;
}

export interface KMeansAssignment {
  pointId: string;
  selectedCenterId: string;
  distances: KMeansDistance[];
}

export type KMeansFramePayload =
  | { phase: "idle"; iteration: 0 }
  | { phase: "initialized"; iteration: 0; centers: KMeansCenter[] }
  | {
      phase: "assign";
      iteration: number;
      centers: KMeansCenter[];
      assignments: KMeansAssignment[];
      sse: number;
      labelsChanged: boolean | null;
    }
  | {
      phase: "update";
      iteration: number;
      centers: KMeansCenter[];
      assignments: KMeansAssignment[];
      sse: number;
      labelsChanged: boolean | null;
      centerShifts: number[];
      maxCenterShift: number;
      emptyClusterReseeds: { centerId: string; pointId: string; reason: "farthest_point" }[];
    }
  | {
      phase: "converged";
      iteration: number;
      centers: KMeansCenter[];
      assignments: KMeansAssignment[];
      sse: number;
      converged: boolean;
      terminationReason: "labels_stable" | "tolerance" | "max_iterations";
    };

export function isKMeansConfiguration(value: unknown): value is KMeansConfiguration {
  if (!isRecord(value)) return false;
  const keys = ["k", "initialization", "maxIterations", "tolerance", "initialCenters"];
  const required = keys.slice(0, 4);
  if (!hasOnlyKeys(value, keys, required)) return false;
  const common = (
    isIntegerAtLeast(value.k, 1) &&
    value.k <= 10 &&
    isIntegerAtLeast(value.maxIterations, 1) &&
    value.maxIterations <= 1000 &&
    typeof value.tolerance === "number" &&
    Number.isFinite(value.tolerance) &&
    value.tolerance >= 0
  );
  if (!common) return false;
  if (value.initialization === "manual") {
    return Array.isArray(value.initialCenters) &&
      value.initialCenters.length === value.k &&
      value.initialCenters.every((center, index) =>
        isPoint2D(center) && center.id === `c${index + 1}`,
      );
  }
  return (value.initialization === "random" || value.initialization === "kmeans++") &&
    !("initialCenters" in value);
}

function isKMeansCenter(value: unknown): value is KMeansCenter {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, ["id", "x", "y", "sourcePointId"]) &&
    typeof value.id === "string" &&
    /^c[1-9][0-9]*$/.test(value.id) &&
    typeof value.x === "number" &&
    Number.isFinite(value.x) &&
    typeof value.y === "number" &&
    Number.isFinite(value.y) &&
    (value.sourcePointId === null || typeof value.sourcePointId === "string")
  );
}

function isKMeansAssignment(value: unknown): value is KMeansAssignment {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, ["pointId", "selectedCenterId", "distances"]) &&
    typeof value.pointId === "string" &&
    typeof value.selectedCenterId === "string" &&
    Array.isArray(value.distances) &&
    value.distances.every(
      (distance) =>
        isRecord(distance) &&
        hasOnlyKeys(distance, ["centerId", "squaredDistance"]) &&
        typeof distance.centerId === "string" &&
        typeof distance.squaredDistance === "number" &&
        Number.isFinite(distance.squaredDistance) &&
        distance.squaredDistance >= 0,
    )
  );
}

function isKMeansReseed(
  value: unknown,
): value is { centerId: string; pointId: string; reason: "farthest_point" } {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, ["centerId", "pointId", "reason"]) &&
    typeof value.centerId === "string" &&
    typeof value.pointId === "string" &&
    value.reason === "farthest_point"
  );
}

export function isKMeansFramePayload(value: unknown): value is KMeansFramePayload {
  if (!isRecord(value) || typeof value.phase !== "string") return false;
  if (value.phase === "idle") return value.iteration === 0 && hasOnlyKeys(value, ["phase", "iteration"]);
  if (value.phase === "initialized") {
    return (
      value.iteration === 0 &&
      hasOnlyKeys(value, ["phase", "iteration", "centers"]) &&
      Array.isArray(value.centers) &&
      value.centers.length > 0 &&
      value.centers.every(isKMeansCenter)
    );
  }
  if (!Array.isArray(value.centers) || !value.centers.length || !value.centers.every(isKMeansCenter)) return false;
  if (
    typeof value.iteration !== "number" ||
    !Number.isInteger(value.iteration) ||
    value.iteration < 1
  ) {
    return false;
  }
  if (value.phase === "assign") {
    return (
      hasOnlyKeys(value, ["phase", "iteration", "centers", "assignments", "sse", "labelsChanged"]) &&
      Array.isArray(value.assignments) &&
      value.assignments.length > 0 &&
      value.assignments.every(isKMeansAssignment) &&
      typeof value.sse === "number" &&
      Number.isFinite(value.sse) &&
      value.sse >= 0 &&
      (value.labelsChanged === null || typeof value.labelsChanged === "boolean")
    );
  }
  if (value.phase === "update") {
    return (
      hasOnlyKeys(value, [
        "phase",
        "iteration",
        "centers",
        "assignments",
        "sse",
        "labelsChanged",
        "centerShifts",
        "maxCenterShift",
        "emptyClusterReseeds",
      ]) &&
      Array.isArray(value.assignments) &&
      value.assignments.length > 0 &&
      value.assignments.every(isKMeansAssignment) &&
      typeof value.sse === "number" &&
      Number.isFinite(value.sse) &&
      value.sse >= 0 &&
      (value.labelsChanged === null || typeof value.labelsChanged === "boolean") &&
      Array.isArray(value.centerShifts) &&
      value.centerShifts.length > 0 &&
      value.centerShifts.every((shift) => typeof shift === "number" && Number.isFinite(shift) && shift >= 0) &&
      typeof value.maxCenterShift === "number" &&
      Number.isFinite(value.maxCenterShift) &&
      value.maxCenterShift >= 0 &&
      Array.isArray(value.emptyClusterReseeds) &&
      value.emptyClusterReseeds.every(isKMeansReseed)
    );
  }
  return (
    value.phase === "converged" &&
    hasOnlyKeys(value, ["phase", "iteration", "centers", "assignments", "sse", "converged", "terminationReason"]) &&
    Array.isArray(value.assignments) &&
    value.assignments.length > 0 &&
    value.assignments.every(isKMeansAssignment) &&
    typeof value.sse === "number" &&
    Number.isFinite(value.sse) &&
    value.sse >= 0 &&
    typeof value.converged === "boolean" &&
    ["labels_stable", "tolerance", "max_iterations"].includes(value.terminationReason as string)
  );
}

function isPoint2D(value: unknown): value is Point2D {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, ["id", "x", "y"]) &&
    typeof value.id === "string" &&
    value.id.length > 0 &&
    typeof value.x === "number" &&
    Number.isFinite(value.x) &&
    typeof value.y === "number" &&
    Number.isFinite(value.y)
  );
}

export function isExperimentDataset(value: unknown): value is ExperimentDataset {
  if (
    !isRecord(value) ||
    !hasOnlyKeys(value, ["datasetVersion", "points"]) ||
    typeof value.datasetVersion !== "string" ||
    value.datasetVersion.length === 0 ||
    !Array.isArray(value.points) ||
    value.points.length < 1 ||
    value.points.length > 500 ||
    !value.points.every(isPoint2D)
  ) {
    return false;
  }
  return hasUniqueStrings(value.points.map((point) => point.id));
}

export function isExperimentFrame(value: unknown): value is ExperimentFrame {
  if (
    !isRecord(value) ||
    !hasOnlyKeys(value, [
      "schemaVersion",
      "frameId",
      "experimentId",
      "experimentVersion",
      "datasetVersion",
      "preprocessVersion",
      "algorithm",
      "configuration",
      "stepIndex",
      "objectIds",
      "terminal",
      "payload",
    ])
  ) {
    return false;
  }
  return (
    value.schemaVersion === SCHEMA_VERSION &&
    isUuid(value.frameId) &&
    isUuid(value.experimentId) &&
    isIntegerAtLeast(value.experimentVersion, 1) &&
    typeof value.datasetVersion === "string" &&
    value.datasetVersion.length > 0 &&
    typeof value.preprocessVersion === "string" &&
    value.preprocessVersion.length > 0 &&
    typeof value.algorithm === "string" &&
    ALGORITHM_IDS.includes(value.algorithm as AlgorithmId) &&
    isJsonObject(value.configuration) &&
    isIntegerAtLeast(value.stepIndex, 0) &&
    isStringArray(value.objectIds) &&
    hasUniqueStrings(value.objectIds) &&
    typeof value.terminal === "boolean" &&
    isJsonObject(value.payload)
  );
}

export function isExperimentSnapshotExport(value: unknown): value is ExperimentSnapshotExport {
  if (
    !isRecord(value) ||
    !hasOnlyKeys(value, [
      "schemaVersion",
      "experimentId",
      "sessionId",
      "version",
      "dataset",
      "preprocessVersion",
      "randomSeed",
      "algorithm",
      "configuration",
      "frames",
    ]) ||
    value.schemaVersion !== SCHEMA_VERSION ||
    !isUuid(value.experimentId) ||
    !isUuid(value.sessionId) ||
    !isIntegerAtLeast(value.version, 1) ||
    !isExperimentDataset(value.dataset) ||
    typeof value.preprocessVersion !== "string" ||
    value.preprocessVersion.length === 0 ||
    !isIntegerAtLeast(value.randomSeed, 0) ||
    value.randomSeed > 0xffffffff ||
    typeof value.algorithm !== "string" ||
    !ALGORITHM_IDS.includes(value.algorithm as AlgorithmId) ||
    !isJsonObject(value.configuration) ||
    !Array.isArray(value.frames) ||
    value.frames.length === 0 ||
    !value.frames.every(isExperimentFrame)
  ) {
    return false;
  }

  const snapshot = value as unknown as ExperimentSnapshotExport;
  return snapshot.frames.every(
    (frame) =>
      frame.experimentId === snapshot.experimentId &&
      frame.experimentVersion <= snapshot.version &&
      frame.datasetVersion === snapshot.dataset.datasetVersion &&
      frame.preprocessVersion === snapshot.preprocessVersion &&
      frame.algorithm === snapshot.algorithm,
  );
}
