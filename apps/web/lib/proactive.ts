import {
  isProactiveIntervention, isProactiveSetting, isUuid,
  type InterventionResponse, type ProactiveIntervention, type ProactiveSetting,
} from "@clustering/contracts";

import { ApiError, request, requestStream } from "./account";

export async function getProactiveSetting(): Promise<ProactiveSetting> {
  const value: unknown = await request("/proactive-settings");
  if (!isProactiveSetting(value)) throw new ApiError("INVALID_RESPONSE", "主动提示设置格式错误。", 200);
  return value;
}

export async function putProactiveSetting(enabled: boolean): Promise<ProactiveSetting> {
  const value: unknown = await request(
    "/proactive-settings", { method: "PUT", body: JSON.stringify({ enabled }) }, true,
  );
  if (!isProactiveSetting(value) || value.enabled !== enabled) {
    throw new ApiError("INVALID_RESPONSE", "主动提示设置未能确认。", 200);
  }
  return value;
}

export async function respondToIntervention(
  sessionId: string, candidateId: string, response: InterventionResponse,
): Promise<void> {
  if (!isUuid(sessionId) || !isUuid(candidateId)) throw new ApiError("INVALID_REQUEST", "提示标识无效。", 0);
  const value: unknown = await request(
    `/sessions/${encodeURIComponent(sessionId)}/interventions/${encodeURIComponent(candidateId)}/respond`,
    { method: "POST", body: JSON.stringify({ response }) }, true,
  );
  if (!value || typeof value !== "object" || (value as { status?: unknown }).status !== response) {
    throw new ApiError("INVALID_RESPONSE", "提示处理结果无效。", 200);
  }
}

export class ProactiveSseDecoder {
  private buffer = "";
  private sequence: number;

  constructor(private readonly sessionId: string, afterSequence = 0) {
    if (!isUuid(sessionId) || !Number.isSafeInteger(afterSequence) || afterSequence < 0) {
      throw new ApiError("INVALID_REQUEST", "主动提示续传参数无效。", 0);
    }
    this.sequence = afterSequence;
  }

  get lastSequence(): number { return this.sequence; }

  push(chunk: string): ProactiveIntervention[] {
    this.buffer += chunk;
    if (this.buffer.length > 1024 * 1024) throw new ApiError("INVALID_STREAM", "主动提示事件过长。", 0);
    const events: ProactiveIntervention[] = [];
    let boundary = this.buffer.search(/\r?\n\r?\n/);
    while (boundary !== -1) {
      const block = this.buffer.slice(0, boundary);
      const ending = this.buffer.slice(boundary).match(/^\r?\n\r?\n/);
      this.buffer = this.buffer.slice(boundary + (ending?.[0].length ?? 2));
      if (block.trim() && !block.trim().startsWith(":")) {
        const id = block.match(/^id: ([0-9]+)$/m)?.[1];
        const type = block.match(/^event: ([a-z_]+)$/m)?.[1];
        const data = block.match(/^data: (.+)$/m)?.[1];
        if (!id || type !== "intervention" || !data) {
          throw new ApiError("INVALID_STREAM", "主动提示事件字段缺失。", 0);
        }
        let value: unknown;
        try { value = JSON.parse(data); }
        catch { throw new ApiError("INVALID_STREAM", "主动提示事件 JSON 无效。", 0); }
        if (!isProactiveIntervention(value) || value.sessionId !== this.sessionId || value.sequence !== Number(id)) {
          throw new ApiError("INVALID_STREAM", "主动提示事件与会话不匹配。", 0);
        }
        if (value.sequence > this.sequence) {
          events.push(value);
          this.sequence = value.sequence;
        }
      }
      boundary = this.buffer.search(/\r?\n\r?\n/);
    }
    return events;
  }

  finish(): void {
    if (this.buffer.trim()) throw new ApiError("INVALID_STREAM", "主动提示事件传输不完整。", 0);
  }
}

export async function readInterventions(
  sessionId: string, afterSequence: number, signal?: AbortSignal,
): Promise<ProactiveIntervention[]> {
  const response = await requestStream(`/sessions/${encodeURIComponent(sessionId)}/stream`, {
    headers: afterSequence ? { "Last-Event-ID": String(afterSequence) } : undefined,
    signal,
    cache: "no-store",
  });
  if (!response.body) throw new ApiError("INVALID_STREAM", "主动提示流不可读取。", 0);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const parser = new ProactiveSseDecoder(sessionId, afterSequence);
  const events: ProactiveIntervention[] = [];
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      events.push(...parser.push(decoder.decode(chunk.value, { stream: true })));
    }
    events.push(...parser.push(decoder.decode()));
    parser.finish();
  } finally {
    reader.releaseLock();
  }
  return events;
}
