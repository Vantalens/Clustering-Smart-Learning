import {
  SCHEMA_VERSION,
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

export type AnimationState = "idle" | "playing" | "paused";
export type LearningEventSource = "student" | "system" | "ai";

export interface ViewState {
  route: string;
  visible: boolean;
  focusedPanel: string | null;
  selectedObjectIds: string[];
  animationState: AnimationState;
  typing: boolean;
}

export interface LearningEvent {
  schemaVersion: SchemaVersion;
  eventId: string;
  sessionId: string;
  sequence: number;
  clientTime: string;
  eventType: string;
  target: string | null;
  payload: JsonObject;
  experimentVersion: number | null;
  viewState: ViewState;
  source: LearningEventSource;
}

const forbiddenPayloadKeys = new Set([
  "password",
  "accesstoken",
  "refreshtoken",
  "apikey",
  "keystrokes",
  "rawkeystrokes",
  "unsenttext",
  "screenshot",
  "screenrecording",
  "audiorecording",
]);

function normalizeKey(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]/g, "");
}

function hasForbiddenPayloadKey(value: unknown): boolean {
  if (Array.isArray(value)) return value.some(hasForbiddenPayloadKey);
  if (!isRecord(value)) return false;
  return Object.entries(value).some(
    ([key, item]) => forbiddenPayloadKeys.has(normalizeKey(key)) || hasForbiddenPayloadKey(item),
  );
}

function isViewState(value: unknown): value is ViewState {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, [
      "route",
      "visible",
      "focusedPanel",
      "selectedObjectIds",
      "animationState",
      "typing",
    ]) &&
    typeof value.route === "string" &&
    value.route.length > 0 &&
    typeof value.visible === "boolean" &&
    (value.focusedPanel === null || typeof value.focusedPanel === "string") &&
    isStringArray(value.selectedObjectIds) &&
    hasUniqueStrings(value.selectedObjectIds) &&
    ["idle", "playing", "paused"].includes(value.animationState as string) &&
    typeof value.typing === "boolean"
  );
}

function isUtcDateTime(value: unknown): value is string {
  return typeof value === "string" && /(?:Z|\+00:00)$/.test(value) && Number.isFinite(Date.parse(value));
}

export function isLearningEvent(value: unknown): value is LearningEvent {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, [
      "schemaVersion",
      "eventId",
      "sessionId",
      "sequence",
      "clientTime",
      "eventType",
      "target",
      "payload",
      "experimentVersion",
      "viewState",
      "source",
    ]) &&
    value.schemaVersion === SCHEMA_VERSION &&
    isUuid(value.eventId) &&
    isUuid(value.sessionId) &&
    isIntegerAtLeast(value.sequence, 1) &&
    isUtcDateTime(value.clientTime) &&
    typeof value.eventType === "string" &&
    /^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$/.test(value.eventType) &&
    (value.target === null || typeof value.target === "string") &&
    isJsonObject(value.payload) &&
    !hasForbiddenPayloadKey(value.payload) &&
    (value.experimentVersion === null || isIntegerAtLeast(value.experimentVersion, 1)) &&
    isViewState(value.viewState) &&
    ["student", "system", "ai"].includes(value.source as string)
  );
}
