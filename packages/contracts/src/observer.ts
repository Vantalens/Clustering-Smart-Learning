import { hasOnlyKeys, hasUniqueStrings, isIntegerAtLeast, isRecord, isStringArray, isUuid } from "./common";

export interface ProactiveSetting {
  enabled: boolean;
}

export interface ProactiveIntervention {
  sequence: number;
  candidateId: string;
  sessionId: string;
  experimentId: string;
  experimentVersion: number;
  ruleCode: "repeated_reset" | "parameter_oscillation" | "metric_not_viewed";
  prompt: string;
  evidenceEventIds: string[];
  expiresAt: string;
}

export type InterventionResponse = "accepted" | "dismissed" | "ignored";

export function isProactiveSetting(value: unknown): value is ProactiveSetting {
  return isRecord(value) && hasOnlyKeys(value, ["enabled"]) && typeof value.enabled === "boolean";
}

export function isProactiveIntervention(value: unknown): value is ProactiveIntervention {
  return isRecord(value) &&
    hasOnlyKeys(value, [
      "sequence", "candidateId", "sessionId", "experimentId", "experimentVersion",
      "ruleCode", "prompt", "evidenceEventIds", "expiresAt",
    ]) &&
    isIntegerAtLeast(value.sequence, 1) &&
    isUuid(value.candidateId) && isUuid(value.sessionId) && isUuid(value.experimentId) &&
    isIntegerAtLeast(value.experimentVersion, 1) &&
    ["repeated_reset", "parameter_oscillation", "metric_not_viewed"].includes(String(value.ruleCode)) &&
    typeof value.prompt === "string" && value.prompt.length > 0 && value.prompt.length <= 500 &&
    isStringArray(value.evidenceEventIds, 2) &&
    value.evidenceEventIds.every(isUuid) && hasUniqueStrings(value.evidenceEventIds) &&
    typeof value.expiresAt === "string" &&
    /(?:Z|\+00:00)$/.test(value.expiresAt) && Number.isFinite(Date.parse(value.expiresAt));
}
