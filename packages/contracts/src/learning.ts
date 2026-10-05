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
