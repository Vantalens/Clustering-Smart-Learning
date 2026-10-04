import { ApiError, request } from "./account";

export interface ResearchConsent {
  status: "not_granted" | "granted" | "withdrawn";
  textVersion: string;
  effectiveAt: string | null;
  enabled: boolean;
}

function requireConsent(value: unknown): ResearchConsent {
  if (!value || typeof value !== "object") throw new ApiError("INVALID_RESPONSE", "研究设置响应无效。", 200);
  const record = value as Record<string, unknown>;
  if (!["not_granted", "granted", "withdrawn"].includes(String(record.status)) ||
      typeof record.textVersion !== "string" ||
      !(record.effectiveAt === null || typeof record.effectiveAt === "string") ||
      typeof record.enabled !== "boolean") {
    throw new ApiError("INVALID_RESPONSE", "研究设置字段无效。", 200);
  }
  return value as ResearchConsent;
}

export async function getResearchConsent(): Promise<ResearchConsent> {
  return requireConsent(await request<unknown>("/research-consent"));
}

export async function putResearchConsent(status: "granted" | "withdrawn", textVersion: string): Promise<ResearchConsent> {
  return requireConsent(await request<unknown>("/research-consent", {
    method: "PUT", body: JSON.stringify({ status, textVersion }),
  }, true));
}

export async function requestDataDeletion(idempotencyKey: string): Promise<{ requestId: string; status: string }> {
  const value: unknown = await request<unknown>("/account/data-deletion-requests", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify({ scope: "account_and_learning_data", confirm: true }),
  }, true);
  if (!value || typeof value !== "object") throw new ApiError("INVALID_RESPONSE", "删除请求响应无效。", 200);
  const record = value as Record<string, unknown>;
  if (typeof record.requestId !== "string" || !["received", "processing"].includes(String(record.status))) {
    throw new ApiError("INVALID_RESPONSE", "删除请求字段无效。", 200);
  }
  return record as { requestId: string; status: string };
}
