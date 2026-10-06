import {
  ALGORITHM_IDS,
  type AlgorithmId,
  hasOnlyKeys,
  isIntegerAtLeast,
  isRecord,
  isStringArray,
} from "./common";

export interface DBSCANConfiguration {
  eps: number;
  minSamples: number;
}

export interface AgglomerativeConfiguration {
  k: number;
  linkage: "single" | "complete" | "average";
}

export interface GMMConfiguration {
  k: number;
  maxIterations: number;
  tolerance: number;
  regularization: number;
}

export interface SpectralConfiguration {
  k: number;
  nNeighbors: number;
  sigma: number;
  maxIterations: number;
}

export interface FuzzyCMeansConfiguration {
  k: number;
  fuzzifier: number;
  maxIterations: number;
  tolerance: number;
}

export interface AlgorithmCapability {
  id: AlgorithmId;
  displayName: string;
  status: "available" | "planned";
  stepGranularity: "full" | "key_stages";
  configurationFields: string[];
  metricIds: string[];
}

export type DBSCANPointStatus =
  | "unvisited"
  | "visited"
  | "provisional_noise"
  | "core"
  | "border"
  | "noise";

export interface DBSCANFramePayload {
  phase: "initialized" | "neighborhood" | "visit" | "provisional_noise" | "cluster_seed" | "expand" | "complete";
  stepIndex: number;
  activePointId: string | null;
  neighborIds: string[];
  clusterCount: number;
  points: { id: string; status: DBSCANPointStatus; clusterId: string | null }[];
  converged: boolean;
  terminationReason: "all_points_visited" | null;
}

export interface AgglomerativeCluster {
  id: string;
  memberIds: string[];
}

export type AgglomerativeFramePayload =
  | {
      phase: "initialized" | "merge";
      stepIndex: number;
      mergeIndex: number;
      leftClusterId: string | null;
      rightClusterId: string | null;
      leftMemberIds: string[];
      rightMemberIds: string[];
      newClusterId: string | null;
      mergeDistance: number | null;
      clusters: AgglomerativeCluster[];
      converged: false;
      terminationReason: null;
    }
  | {
      phase: "complete";
      stepIndex: number;
      mergeIndex: number;
      clusters: AgglomerativeCluster[];
      cutK: number;
      cutClusters: AgglomerativeCluster[];
      converged: true;
      terminationReason: "full_tree_built";
    };

export function isDBSCANConfiguration(value: unknown): value is DBSCANConfiguration {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, ["eps", "minSamples"]) &&
    typeof value.eps === "number" &&
    Number.isFinite(value.eps) &&
    value.eps > 0 &&
    isIntegerAtLeast(value.minSamples, 1)
  );
}

export function isAgglomerativeConfiguration(value: unknown): value is AgglomerativeConfiguration {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, ["k", "linkage"]) &&
    isIntegerAtLeast(value.k, 1) &&
    ["single", "complete", "average"].includes(value.linkage as string)
  );
}

function finite(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function isGMMConfiguration(value: unknown): value is GMMConfiguration {
  return isRecord(value) && hasOnlyKeys(value, ["k", "maxIterations", "tolerance", "regularization"]) &&
    isIntegerAtLeast(value.k, 1) && value.k <= 10 &&
    isIntegerAtLeast(value.maxIterations, 1) && value.maxIterations <= 300 &&
    finite(value.tolerance) && value.tolerance >= 0 &&
    finite(value.regularization) && value.regularization >= 1e-12 && value.regularization <= 1;
}

export function isSpectralConfiguration(value: unknown): value is SpectralConfiguration {
  return isRecord(value) && hasOnlyKeys(value, ["k", "nNeighbors", "sigma", "maxIterations"]) &&
    isIntegerAtLeast(value.k, 1) && value.k <= 10 &&
    isIntegerAtLeast(value.nNeighbors, 1) && value.nNeighbors <= 20 &&
    finite(value.sigma) && value.sigma > 0 &&
    isIntegerAtLeast(value.maxIterations, 1) && value.maxIterations <= 300;
}

export function isFuzzyCMeansConfiguration(value: unknown): value is FuzzyCMeansConfiguration {
  return isRecord(value) && hasOnlyKeys(value, ["k", "fuzzifier", "maxIterations", "tolerance"]) &&
    isIntegerAtLeast(value.k, 1) && value.k <= 10 &&
    finite(value.fuzzifier) && value.fuzzifier > 1 && value.fuzzifier <= 5 &&
    isIntegerAtLeast(value.maxIterations, 1) && value.maxIterations <= 300 &&
    finite(value.tolerance) && value.tolerance >= 0;
}

export function isAlgorithmCapability(value: unknown): value is AlgorithmCapability {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, ["id", "displayName", "status", "stepGranularity", "configurationFields", "metricIds"]) &&
    typeof value.id === "string" &&
    ALGORITHM_IDS.includes(value.id as AlgorithmId) &&
    typeof value.displayName === "string" &&
    value.displayName.length > 0 &&
    (value.status === "available" || value.status === "planned") &&
    (value.stepGranularity === "full" || value.stepGranularity === "key_stages") &&
    isStringArray(value.configurationFields) &&
    isStringArray(value.metricIds)
  );
}

function isCluster(value: unknown): value is AgglomerativeCluster {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, ["id", "memberIds"]) &&
    typeof value.id === "string" &&
    /^h[1-9][0-9]*$/.test(value.id) &&
    isStringArray(value.memberIds) &&
    value.memberIds.length > 0
  );
}

export function isDBSCANFramePayload(value: unknown): value is DBSCANFramePayload {
  if (!isRecord(value) || !hasOnlyKeys(value, [
    "phase", "stepIndex", "activePointId", "neighborIds", "clusterCount", "points", "converged", "terminationReason",
  ])) return false;
  return (
    ["initialized", "neighborhood", "visit", "provisional_noise", "cluster_seed", "expand", "complete"].includes(value.phase as string) &&
    isIntegerAtLeast(value.stepIndex, 0) &&
    (value.activePointId === null || typeof value.activePointId === "string") &&
    isStringArray(value.neighborIds) &&
    isIntegerAtLeast(value.clusterCount, 0) &&
    Array.isArray(value.points) &&
    value.points.length > 0 &&
    value.points.every((point) =>
      isRecord(point) &&
      hasOnlyKeys(point, ["id", "status", "clusterId"]) &&
      typeof point.id === "string" &&
      ["unvisited", "visited", "provisional_noise", "core", "border", "noise"].includes(point.status as string) &&
      (point.clusterId === null || typeof point.clusterId === "string")) &&
    typeof value.converged === "boolean" &&
    (value.phase === "complete" ? value.converged === true && value.terminationReason === "all_points_visited" : value.converged === false && value.terminationReason === null)
  );
}

export function isAgglomerativeFramePayload(value: unknown): value is AgglomerativeFramePayload {
  if (!isRecord(value) || !isIntegerAtLeast(value.stepIndex, 0) || !isIntegerAtLeast(value.mergeIndex, 0) ||
    !Array.isArray(value.clusters) || !value.clusters.every(isCluster)) return false;
  if (value.phase === "complete") {
    return hasOnlyKeys(value, ["phase", "stepIndex", "mergeIndex", "clusters", "cutK", "cutClusters", "converged", "terminationReason"]) &&
      isIntegerAtLeast(value.cutK, 1) && Array.isArray(value.cutClusters) && value.cutClusters.every(isCluster) &&
      value.converged === true && value.terminationReason === "full_tree_built";
  }
  return (
    (value.phase === "initialized" || value.phase === "merge") &&
    hasOnlyKeys(value, ["phase", "stepIndex", "mergeIndex", "leftClusterId", "rightClusterId", "leftMemberIds", "rightMemberIds", "newClusterId", "mergeDistance", "clusters", "converged", "terminationReason"]) &&
    (value.leftClusterId === null || typeof value.leftClusterId === "string") &&
    (value.rightClusterId === null || typeof value.rightClusterId === "string") &&
    isStringArray(value.leftMemberIds) && isStringArray(value.rightMemberIds) &&
    (value.newClusterId === null || typeof value.newClusterId === "string") &&
    (value.mergeDistance === null || typeof value.mergeDistance === "number" && Number.isFinite(value.mergeDistance) && value.mergeDistance >= 0) &&
    value.converged === false && value.terminationReason === null
  );
}

export interface PointWeights { pointId: string; values: number[] }
export interface GMMComponent {
  id: string;
  mean: [number, number];
  covariance: [[number, number], [number, number]];
  weight: number;
}
export interface GMMFramePayload {
  phase: "initialized" | "expectation" | "maximization" | "complete";
  stepIndex: number;
  iteration: number;
  components: GMMComponent[];
  responsibilities?: PointWeights[];
  logLikelihood?: number;
  reseededComponentIds?: string[];
  converged: boolean;
  terminationReason: "tolerance" | "max_iterations" | null;
}

export interface SpectralFramePayload {
  phase: "initialized" | "similarity_graph" | "laplacian" | "embedding" | "partition" | "complete";
  stepIndex: number;
  converged: boolean;
  terminationReason: "partition_finished" | null;
  pointIds?: string[];
  graphType?: "symmetric_knn_rbf";
  edges?: { leftPointId: string; rightPointId: string; distance: number; weight: number }[];
  normalization?: "symmetric";
  degrees?: number[];
  eigenvalues?: number[];
  vectors?: PointWeights[];
  labels?: { pointId: string; clusterId: string }[];
  embeddingCenters?: { id: string; values: number[] }[];
  partitionIterations?: number;
}

export interface FuzzyCMeansFramePayload {
  phase: "initialized" | "center_update" | "membership_update" | "complete";
  stepIndex: number;
  iteration: number;
  centers?: { id: string; x: number; y: number }[];
  memberships?: PointWeights[];
  objective?: number;
  converged: boolean;
  terminationReason: "tolerance" | "max_iterations" | null;
}

function numberArray(value: unknown): value is number[] {
  return Array.isArray(value) && value.every(finite);
}

function pointWeights(value: unknown): value is PointWeights[] {
  return Array.isArray(value) && value.length > 0 && value.every((row) =>
    isRecord(row) && hasOnlyKeys(row, ["pointId", "values"]) &&
    typeof row.pointId === "string" && numberArray(row.values) &&
    row.values.length > 0 && row.values.every((weight) => weight >= 0 && weight <= 1) &&
    Math.abs(row.values.reduce((sum, weight) => sum + weight, 0) - 1) < 1e-6);
}

function twoNumbers(value: unknown): value is [number, number] {
  return Array.isArray(value) && value.length === 2 && value.every(finite);
}

function completed(value: Record<string, unknown>, reason: string[]): boolean {
  if (value.phase !== "complete") {
    return value.converged === false && value.terminationReason === null;
  }
  if (!reason.includes(value.terminationReason as string)) return false;
  return value.converged === (value.terminationReason !== "max_iterations");
}

export function isGMMFramePayload(value: unknown): value is GMMFramePayload {
  if (!isRecord(value) || !["initialized", "expectation", "maximization", "complete"].includes(value.phase as string) ||
    !isIntegerAtLeast(value.stepIndex, 0) || !isIntegerAtLeast(value.iteration, 0) ||
    !completed(value, ["tolerance", "max_iterations"]) ||
    !Array.isArray(value.components) || value.components.length === 0 ||
    !value.components.every((component) => isRecord(component) &&
      typeof component.id === "string" && twoNumbers(component.mean) &&
      Array.isArray(component.covariance) && component.covariance.length === 2 &&
      component.covariance.every(twoNumbers) && finite(component.weight) &&
      component.weight >= 0 && component.weight <= 1)) return false;
  if (value.phase === "expectation" || value.phase === "complete") {
    return pointWeights(value.responsibilities) && finite(value.logLikelihood);
  }
  if (value.phase === "maximization") return isStringArray(value.reseededComponentIds);
  return true;
}

function spectralLabels(value: unknown): boolean {
  return Array.isArray(value) && value.length > 0 && value.every((row) =>
    isRecord(row) && typeof row.pointId === "string" && typeof row.clusterId === "string");
}

export function isSpectralFramePayload(value: unknown): value is SpectralFramePayload {
  if (!isRecord(value) || !isIntegerAtLeast(value.stepIndex, 0) ||
    !completed(value, ["partition_finished"])) return false;
  switch (value.phase) {
    case "initialized": return isStringArray(value.pointIds) && value.pointIds.length > 0;
    case "similarity_graph": return value.graphType === "symmetric_knn_rbf" &&
      Array.isArray(value.edges) && value.edges.every((edge) => isRecord(edge) &&
        typeof edge.leftPointId === "string" && typeof edge.rightPointId === "string" &&
        finite(edge.distance) && edge.distance >= 0 && finite(edge.weight) &&
        edge.weight >= 0 && edge.weight <= 1);
    case "laplacian": return value.normalization === "symmetric" &&
      numberArray(value.degrees) && numberArray(value.eigenvalues);
    case "embedding": return Array.isArray(value.vectors) && value.vectors.length > 0 &&
      value.vectors.every((row) => isRecord(row) && typeof row.pointId === "string" && numberArray(row.values));
    case "partition": return spectralLabels(value.labels) &&
      Array.isArray(value.embeddingCenters) && value.embeddingCenters.every((row) =>
        isRecord(row) && typeof row.id === "string" && numberArray(row.values)) &&
      isIntegerAtLeast(value.partitionIterations, 1);
    case "complete": return spectralLabels(value.labels) && isIntegerAtLeast(value.partitionIterations, 1);
    default: return false;
  }
}

function fuzzyCenters(value: unknown): boolean {
  return Array.isArray(value) && value.length > 0 && value.every((center) =>
    isRecord(center) && typeof center.id === "string" && finite(center.x) && finite(center.y));
}

export function isFuzzyCMeansFramePayload(value: unknown): value is FuzzyCMeansFramePayload {
  if (!isRecord(value) || !isIntegerAtLeast(value.stepIndex, 0) ||
    !isIntegerAtLeast(value.iteration, 0) ||
    !completed(value, ["tolerance", "max_iterations"])) return false;
  switch (value.phase) {
    case "initialized": return pointWeights(value.memberships);
    case "center_update": return fuzzyCenters(value.centers);
    case "membership_update":
    case "complete": return fuzzyCenters(value.centers) && pointWeights(value.memberships) &&
      finite(value.objective) && value.objective >= 0;
    default: return false;
  }
}
