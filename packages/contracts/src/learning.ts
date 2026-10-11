import { hasOnlyKeys, hasUniqueStrings, isRecord, isStringArray, isUuid } from "./common";

export interface MasteryInterval {
  lower: number;
  upper: number;
  rulesVersion: string;
  evidenceIds: string[];
  reason: string;
}

export interface LearningMapNode {
  id: string;
  label: string;
  prerequisiteIds: string[];
  contentStatus: "pending_review";
  mastery: MasteryInterval | null;
}

export interface LearningMap {
  catalogVersion: string;
  nodes: LearningMapNode[];
}

export interface ReviewItem {
  id: string;
  knowledgeNodeId: string;
  dueAt: string;
  reason: "review_foundations" | "reinforce" | "maintain";
}

export interface ReviewPage {
  items: ReviewItem[];
  nextCursor: string | null;
}

export interface AssessmentTask {
  id: string;
  version: string;
  knowledgeNodeId: string;
  title: string;
  predictionPrompt: string;
  predictionChoices: ("c1" | "c2")[];
  explanationPrompt: string;
  explanationChoices: ("nearest_center" | "largest_cluster" | "random_seed")[];
  contentStatus: "program_verified";
}

export interface AssessmentRunResult {
  targetPointId: string;
  selectedCenterId: string;
  squaredDistances: Record<string, number>;
}

export interface AssessmentAttempt {
  attemptId: string;
  task: AssessmentTask;
  experimentId: string;
  experimentVersion: number;
  frameId: string;
  result: AssessmentRunResult;
  status: "awaiting_explanation" | "completed";
}

export interface AssessmentOutcome {
  attemptId: string;
  predictionScore: number;
  explanationScore: number;
  evidenceIds: string[];
  mastery: MasteryInterval | null;
  review: ReviewItem | null;
}

function isInterval(value: unknown): value is MasteryInterval {
  return isRecord(value) &&
    hasOnlyKeys(value, ["lower", "upper", "rulesVersion", "evidenceIds", "reason"]) &&
    typeof value.lower === "number" && Number.isFinite(value.lower) && value.lower >= 0 &&
    typeof value.upper === "number" && Number.isFinite(value.upper) && value.upper <= 1 &&
    value.lower <= value.upper &&
    typeof value.rulesVersion === "string" && value.rulesVersion.length > 0 &&
    isStringArray(value.evidenceIds, 2) && value.evidenceIds.every(isUuid) &&
    hasUniqueStrings(value.evidenceIds) && typeof value.reason === "string" && value.reason.length > 0;
}

export function isLearningMap(value: unknown): value is LearningMap {
  if (!isRecord(value) || !hasOnlyKeys(value, ["catalogVersion", "nodes"]) ||
      typeof value.catalogVersion !== "string" || !Array.isArray(value.nodes)) return false;
  const nodes = value.nodes;
  if (!nodes.every((node) => isRecord(node) &&
    hasOnlyKeys(node, ["id", "label", "prerequisiteIds", "contentStatus", "mastery"]) &&
    typeof node.id === "string" && node.id.length > 0 &&
    typeof node.label === "string" && node.label.length > 0 &&
    isStringArray(node.prerequisiteIds) && hasUniqueStrings(node.prerequisiteIds) &&
    node.contentStatus === "pending_review" &&
    (node.mastery === null || isInterval(node.mastery)))) return false;
  const ids = nodes.map((node) => node.id as string);
  return hasUniqueStrings(ids) && nodes.every((node) =>
    (node.prerequisiteIds as string[]).every((id) => ids.includes(id) && id !== node.id));
}

function isUtcTimestamp(value: unknown): value is string {
  return typeof value === "string" && /(?:Z|\+00:00)$/.test(value) &&
    Number.isFinite(Date.parse(value));
}

export function isReviewPage(value: unknown): value is ReviewPage {
  return isRecord(value) && hasOnlyKeys(value, ["items", "nextCursor"]) &&
    Array.isArray(value.items) && value.items.every((item) =>
      isRecord(item) && hasOnlyKeys(item, ["id", "knowledgeNodeId", "dueAt", "reason"]) &&
      isUuid(item.id) && typeof item.knowledgeNodeId === "string" && item.knowledgeNodeId.length > 0 &&
      isUtcTimestamp(item.dueAt) &&
      ["review_foundations", "reinforce", "maintain"].includes(String(item.reason))) &&
    (value.nextCursor === null || typeof value.nextCursor === "string") &&
    hasUniqueStrings(value.items.map((item) => item.id as string));
}

export function isAssessmentTask(value: unknown): value is AssessmentTask {
  return isRecord(value) &&
    hasOnlyKeys(value, [
      "id", "version", "knowledgeNodeId", "title", "predictionPrompt",
      "predictionChoices", "explanationPrompt", "explanationChoices", "contentStatus",
    ]) &&
    [value.id, value.version, value.knowledgeNodeId, value.title,
      value.predictionPrompt, value.explanationPrompt].every(
      (item) => typeof item === "string" && item.length > 0,
    ) &&
    Array.isArray(value.predictionChoices) && value.predictionChoices.length === 2 &&
    value.predictionChoices.every((item) => ["c1", "c2"].includes(String(item))) &&
    Array.isArray(value.explanationChoices) && value.explanationChoices.length === 3 &&
    value.explanationChoices.every((item) =>
      ["nearest_center", "largest_cluster", "random_seed"].includes(String(item))) &&
    value.contentStatus === "program_verified";
}

export function isAssessmentAttempt(value: unknown): value is AssessmentAttempt {
  if (!isRecord(value) || !hasOnlyKeys(value, [
    "attemptId", "task", "experimentId", "experimentVersion", "frameId", "result", "status",
  ]) || !isUuid(value.attemptId) || !isAssessmentTask(value.task) ||
      !isUuid(value.experimentId) || !Number.isInteger(value.experimentVersion) ||
      Number(value.experimentVersion) < 1 || !isUuid(value.frameId) ||
      !["awaiting_explanation", "completed"].includes(String(value.status)) ||
      !isRecord(value.result) || !hasOnlyKeys(value.result, [
        "targetPointId", "selectedCenterId", "squaredDistances",
      ]) || typeof value.result.targetPointId !== "string" ||
      typeof value.result.selectedCenterId !== "string" ||
      !isRecord(value.result.squaredDistances)) return false;
  return Object.values(value.result.squaredDistances).every(
    (distance) => typeof distance === "number" && Number.isFinite(distance) && distance >= 0,
  );
}

export function isAssessmentOutcome(value: unknown): value is AssessmentOutcome {
  return isRecord(value) && hasOnlyKeys(value, [
    "attemptId", "predictionScore", "explanationScore", "evidenceIds", "mastery", "review",
  ]) && isUuid(value.attemptId) &&
    [value.predictionScore, value.explanationScore].every(
      (score) => typeof score === "number" && Number.isFinite(score) && score >= 0 && score <= 1,
    ) && isStringArray(value.evidenceIds, 2) && value.evidenceIds.every(isUuid) &&
    (value.mastery === null || isInterval(value.mastery)) &&
    (value.review === null || isReviewPage({ items: [value.review], nextCursor: null }));
}
