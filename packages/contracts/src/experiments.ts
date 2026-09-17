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
