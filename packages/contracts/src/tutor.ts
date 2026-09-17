import {
  SCHEMA_VERSION,
  type SchemaVersion,
  hasOnlyKeys,
  isIntegerAtLeast,
  isRecord,
  isUuid,
} from "./common";
import { isTeachingAction, type TeachingAction } from "./actions";

interface TutorStreamEventBase {
  schemaVersion: SchemaVersion;
  eventId: string;
  turnId: string;
  sequence: number;
  experimentVersion: number | null;
}

export type TutorStreamEvent =
  | (TutorStreamEventBase & { type: "text_delta"; data: { text: string } })
  | (TutorStreamEventBase & {
      type: "citation";
      data: { citationId: string; sourceId: string; title: string | null; url: string | null };
    })
  | (TutorStreamEventBase & { type: "teaching_action"; data: { action: TeachingAction } })
  | (TutorStreamEventBase & {
      type: "usage";
      data: { inputTokens: number; outputTokens: number; model: string | null };
    })
  | (TutorStreamEventBase & {
      type: "completed";
      data: { finishReason: "stop" | "length" | "cancelled"; messageId: string | null };
    })
  | (TutorStreamEventBase & {
      type: "failed";
      data: { code: string; message: string; retryable: boolean };
    });

function isNullableString(value: unknown): boolean {
  return value === null || typeof value === "string";
}

function isNullableUrl(value: unknown): boolean {
  if (value === null) return true;
  if (typeof value !== "string") return false;
  try {
    new URL(value);
    return true;
  } catch {
    return false;
  }
}

function isEventData(type: string, value: unknown): boolean {
  if (!isRecord(value)) return false;
  switch (type) {
    case "text_delta":
      return hasOnlyKeys(value, ["text"]) && typeof value.text === "string" && value.text.length > 0;
    case "citation":
      return (
        hasOnlyKeys(value, ["citationId", "sourceId", "title", "url"]) &&
        typeof value.citationId === "string" &&
        value.citationId.length > 0 &&
        typeof value.sourceId === "string" &&
        value.sourceId.length > 0 &&
        isNullableString(value.title) &&
        isNullableUrl(value.url)
      );
    case "teaching_action":
      return hasOnlyKeys(value, ["action"]) && isTeachingAction(value.action);
    case "usage":
      return (
        hasOnlyKeys(value, ["inputTokens", "outputTokens", "model"]) &&
        isIntegerAtLeast(value.inputTokens, 0) &&
        isIntegerAtLeast(value.outputTokens, 0) &&
        isNullableString(value.model)
      );
    case "completed":
      return (
        hasOnlyKeys(value, ["finishReason", "messageId"]) &&
        ["stop", "length", "cancelled"].includes(value.finishReason as string) &&
        (value.messageId === null || isUuid(value.messageId))
      );
    case "failed":
      return (
        hasOnlyKeys(value, ["code", "message", "retryable"]) &&
        typeof value.code === "string" &&
        value.code.length > 0 &&
        typeof value.message === "string" &&
        value.message.length > 0 &&
        typeof value.retryable === "boolean"
      );
    default:
      return false;
  }
}

export function isTutorStreamEvent(value: unknown): value is TutorStreamEvent {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, [
      "schemaVersion",
      "eventId",
      "turnId",
      "sequence",
      "experimentVersion",
      "type",
      "data",
    ]) &&
    value.schemaVersion === SCHEMA_VERSION &&
    isUuid(value.eventId) &&
    isUuid(value.turnId) &&
    isIntegerAtLeast(value.sequence, 1) &&
    (value.experimentVersion === null || isIntegerAtLeast(value.experimentVersion, 1)) &&
    typeof value.type === "string" &&
    isEventData(value.type, value.data)
  );
}
