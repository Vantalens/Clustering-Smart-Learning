import { isTeachingAction, isTutorStreamEvent, isUuid, type TeachingAction, type TutorStreamEvent } from "@clustering/contracts";
import { ApiError, request, requestStream } from "./account";

export interface TutorMessage {
  turnId: string;
  role: "student" | "assistant";
  content: string;
  experimentVersion: number;
}

export interface TutorMessagePage {
  items: TutorMessage[];
  nextCursor: string | null;
}

export interface TutorFrameContext {
  experimentId: string;
  experimentVersion: number;
  frameId: string;
}

export function teachingActionMatchesFrame(
  action: TeachingAction,
  frame: TutorFrameContext | null,
): boolean {
  return frame !== null &&
    action.experimentId === frame.experimentId &&
    action.experimentVersion === frame.experimentVersion &&
    action.frameId === frame.frameId;
}

export function tutorTurnPayload(
  conversationId: string, studentMessage: string, experimentId: string,
  experimentVersion: number, frameId: string,
) {
  return { conversationId, studentMessage, experimentId, experimentVersion, frameId };
}

function requireRecord(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new ApiError("INVALID_RESPONSE", "Tutor 响应格式错误。", 200);
  }
  return value as Record<string, unknown>;
}

export async function createConversation(sessionId: string): Promise<string> {
  const value = requireRecord(await request<unknown>(
    "/conversations", { method: "POST", body: JSON.stringify({ sessionId }) }, true,
  ));
  if (!isUuid(value.id) || value.status !== "active") throw new ApiError("INVALID_RESPONSE", "Tutor 会话格式错误。", 200);
  return value.id;
}

export async function getMessages(conversationId: string, cursor?: string): Promise<TutorMessagePage> {
  const suffix = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
  const value = requireRecord(await request<unknown>(
    `/conversations/${encodeURIComponent(conversationId)}/messages${suffix}`,
  ));
  if (!Array.isArray(value.items) || !(value.nextCursor === null || isUuid(value.nextCursor))) {
    throw new ApiError("INVALID_RESPONSE", "Tutor 消息列表格式错误。", 200);
  }
  const items: TutorMessage[] = value.items.map((item: unknown) => {
    const message = requireRecord(item);
    if (!isUuid(message.turnId) || !["student", "assistant"].includes(String(message.role)) ||
        typeof message.content !== "string" || !Number.isInteger(message.experimentVersion) ||
        Number(message.experimentVersion) < 1) {
      throw new ApiError("INVALID_RESPONSE", "Tutor 消息内容格式错误。", 200);
    }
    return message as unknown as TutorMessage;
  });
  return { items, nextCursor: value.nextCursor as string | null };
}

export async function createTurn(
  conversationId: string, studentMessage: string, experimentId: string,
  experimentVersion: number, frameId: string, idempotencyKey: string,
): Promise<string> {
  const value = requireRecord(await request<unknown>("/tutor/turns", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify(tutorTurnPayload(
      conversationId, studentMessage, experimentId, experimentVersion, frameId,
    )),
  }, true));
  if (!isUuid(value.turnId) || value.status !== "queued") {
    throw new ApiError("INVALID_RESPONSE", "Tutor 回合格式错误。", 200);
  }
  return value.turnId;
}

export async function stopTurn(turnId: string): Promise<string> {
  const value = requireRecord(await request<unknown>(
    `/tutor/turns/${encodeURIComponent(turnId)}/stop`, { method: "POST", body: "{}" }, true,
  ));
  if (typeof value.status !== "string") throw new ApiError("INVALID_RESPONSE", "停止响应格式错误。", 200);
  return value.status;
}

export async function regenerateTurn(turnId: string): Promise<string> {
  const value = requireRecord(await request<unknown>(
    `/tutor/turns/${encodeURIComponent(turnId)}/regenerate`, { method: "POST", body: "{}" }, true,
  ));
  if (!isUuid(value.turnId) || value.basedOn !== turnId || value.status !== "queued") {
    throw new ApiError("INVALID_RESPONSE", "重新生成响应格式错误。", 200);
  }
  return value.turnId;
}

export async function confirmTeachingAction(actionId: string, experimentVersion: number): Promise<TeachingAction> {
  const value = requireRecord(await request<unknown>(
    `/teaching-actions/${encodeURIComponent(actionId)}/confirm`,
    { method: "POST", body: JSON.stringify({ expectedExperimentVersion: experimentVersion }) }, true,
  ));
  if (value.status !== "confirmed" || !isTeachingAction(value.action) ||
      value.action.actionId !== actionId || value.action.experimentVersion !== experimentVersion) {
    throw new ApiError("INVALID_RESPONSE", "教学动作确认结果无效。", 200);
  }
  return value.action;
}

export async function dismissTeachingAction(actionId: string): Promise<void> {
  const value = requireRecord(await request<unknown>(
    `/teaching-actions/${encodeURIComponent(actionId)}/dismiss`,
    { method: "POST", body: JSON.stringify({ reason: "not_now" }) }, true,
  ));
  if (value.status !== "rejected") throw new ApiError("INVALID_RESPONSE", "教学动作拒绝结果无效。", 200);
}

export class TutorSseDecoder {
  private buffer = "";
  private sequence: number;

  constructor(private readonly turnId: string, afterSequence = 0) {
    this.sequence = afterSequence;
  }

  get lastSequence(): number { return this.sequence; }

  push(chunk: string): TutorStreamEvent[] {
    this.buffer += chunk;
    if (this.buffer.length > 1024 * 1024) throw new ApiError("INVALID_STREAM", "Tutor 事件过长。", 0);
    const events: TutorStreamEvent[] = [];
    let boundary = this.buffer.search(/\r?\n\r?\n/);
    while (boundary !== -1) {
      const block = this.buffer.slice(0, boundary);
      const ending = this.buffer.slice(boundary).match(/^\r?\n\r?\n/);
      this.buffer = this.buffer.slice(boundary + (ending?.[0].length ?? 2));
      const id = block.match(/^id: ([0-9]+)$/m)?.[1];
      const type = block.match(/^event: ([a-z_]+)$/m)?.[1];
      const data = block.match(/^data: (.+)$/m)?.[1];
      if (!id || !type || !data) throw new ApiError("INVALID_STREAM", "Tutor 事件字段缺失。", 0);
      let value: unknown;
      try { value = JSON.parse(data); } catch { throw new ApiError("INVALID_STREAM", "Tutor 事件 JSON 无效。", 0); }
      if (!isTutorStreamEvent(value) || value.turnId !== this.turnId ||
          value.sequence !== Number(id) || value.type !== type) {
        throw new ApiError("INVALID_STREAM", "Tutor 事件与回合不匹配。", 0);
      }
      if (value.sequence > this.sequence) {
        if (value.sequence !== this.sequence + 1) throw new ApiError("EVENT_GAP", "回答事件有缺口，请重新连接。", 0);
        events.push(value);
        this.sequence = value.sequence;
      }
      boundary = this.buffer.search(/\r?\n\r?\n/);
    }
    return events;
  }

  finish(): void {
    if (this.buffer.trim()) throw new ApiError("INVALID_STREAM", "Tutor 事件传输不完整。", 0);
  }
}

export async function readTutorEvents(
  turnId: string, afterSequence: number, onEvent: (event: TutorStreamEvent) => void, signal?: AbortSignal,
): Promise<number> {
  const response = await requestStream(`/tutor/turns/${encodeURIComponent(turnId)}/stream`, {
    headers: afterSequence ? { "Last-Event-ID": String(afterSequence) } : undefined,
    signal,
    cache: "no-store",
  });
  if (!response.body) throw new ApiError("INVALID_STREAM", "Tutor 流不可读取。", 0);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const parser = new TutorSseDecoder(turnId, afterSequence);
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      for (const event of parser.push(decoder.decode(chunk.value, { stream: true }))) onEvent(event);
    }
    for (const event of parser.push(decoder.decode())) onEvent(event);
    parser.finish();
  } finally {
    reader.releaseLock();
  }
  return parser.lastSequence;
}
