import {
  SCHEMA_VERSION,
  type JsonValue,
  type SchemaVersion,
  hasOnlyKeys,
  isIntegerAtLeast,
  isJsonValue,
  isRecord,
  isStringArray,
  isUuid,
} from "./common";

export type MetricId = "inertia" | "centroid_shift" | "label_changes";
export type ExecutionMode = "automatic" | "confirmation_required";

export type TeachingActionPayload =
  | { type: "highlight_points"; pointIds: string[] }
  | { type: "highlight_centroids"; centroidIds: string[] }
  | { type: "show_distance_lines"; pointIds: string[] }
  | { type: "focus_iteration"; iteration: number }
  | { type: "show_metric"; metric: MetricId }
  | { type: "pause_animation" }
  | { type: "create_prediction_prompt"; prompt: string }
  | { type: "suggest_parameter"; name: string; value: JsonValue; reason: string }
  | { type: "suggest_scenario"; scenarioId: string; reason: string };

export interface TeachingAction {
  schemaVersion: SchemaVersion;
  actionId: string;
  experimentId?: string | null;
  frameId?: string | null;
  experimentVersion: number;
  executionMode: ExecutionMode;
  action: TeachingActionPayload;
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === "string" && value.length > 0;
}

function isTeachingActionPayload(value: unknown): value is TeachingActionPayload {
  if (!isRecord(value) || typeof value.type !== "string") return false;
  switch (value.type) {
    case "highlight_points":
    case "show_distance_lines":
      return hasOnlyKeys(value, ["type", "pointIds"]) && isStringArray(value.pointIds, 1);
    case "highlight_centroids":
      return hasOnlyKeys(value, ["type", "centroidIds"]) && isStringArray(value.centroidIds, 1);
    case "focus_iteration":
      return hasOnlyKeys(value, ["type", "iteration"]) && isIntegerAtLeast(value.iteration, 0);
    case "show_metric":
      return (
        hasOnlyKeys(value, ["type", "metric"]) &&
        ["inertia", "centroid_shift", "label_changes"].includes(value.metric as string)
      );
    case "pause_animation":
      return hasOnlyKeys(value, ["type"]);
    case "create_prediction_prompt":
      return hasOnlyKeys(value, ["type", "prompt"]) && isNonEmptyString(value.prompt);
    case "suggest_parameter":
      return (
        hasOnlyKeys(value, ["type", "name", "value", "reason"]) &&
        isNonEmptyString(value.name) &&
        isJsonValue(value.value) &&
        isNonEmptyString(value.reason)
      );
    case "suggest_scenario":
      return (
        hasOnlyKeys(value, ["type", "scenarioId", "reason"]) &&
        isNonEmptyString(value.scenarioId) &&
        isNonEmptyString(value.reason)
      );
    default:
      return false;
  }
}

export function isTeachingAction(value: unknown): value is TeachingAction {
  if (
    !isRecord(value) ||
    !hasOnlyKeys(value, [
      "schemaVersion",
      "actionId",
      "experimentId",
      "frameId",
      "experimentVersion",
      "executionMode",
      "action",
    ], ["schemaVersion", "actionId", "experimentVersion", "executionMode", "action"]) ||
    value.schemaVersion !== SCHEMA_VERSION ||
    !isUuid(value.actionId) ||
    (value.experimentId != null && !isUuid(value.experimentId)) ||
    (value.frameId != null && !isUuid(value.frameId)) ||
    !isIntegerAtLeast(value.experimentVersion, 1) ||
    !isTeachingActionPayload(value.action)
  ) {
    return false;
  }
  const confirmationRequired = ["suggest_parameter", "suggest_scenario"].includes(value.action.type);
  return value.executionMode === (confirmationRequired ? "confirmation_required" : "automatic");
}
