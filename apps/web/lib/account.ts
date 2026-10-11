export interface AccountProfile {
  id: string;
  email: string;
}

export interface LearningSessionSummary {
  id: string;
  knowledgeNodeId: string;
  status: "active" | "paused" | "completed" | "abandoned";
  createdAt: string;
}

export interface LearningSessionDetail {
  id: string;
  status: LearningSessionSummary["status"];
  knowledgeNodeId: string;
  latestExperimentId: string | null;
  latestExperimentVersion: number | null;
  nextEventSequence: number;
}

export interface ReplayItem {
  kind: "experiment" | "event";
  at: string;
  experimentId?: string;
  version?: number;
  operation?: string;
  eventId?: string;
  sequence?: number;
}

export interface ReplayPage {
  items: ReplayItem[];
  nextCursor: string | null;
}

export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

const apiBase = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
let refreshInFlight: Promise<AccountProfile> | null = null;

export function csrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const prefix = "csl_csrf=";
  const match = document.cookie.split("; ").find((cookie) => cookie.startsWith(prefix));
  return match ? decodeURIComponent(match.slice(prefix.length)) : null;
}

export async function request<T>(path: string, init: RequestInit = {}, csrf = false, canRetry = true): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body !== undefined) headers.set("Content-Type", "application/json");
  if (csrf) {
    const token = csrfCookie();
    if (!token) throw new ApiError("CSRF_MISSING", "请求验证已失效，请重新登录。", 403);
    headers.set("X-CSRF-Token", token);
  }
  let response: Response;
  try {
    response = await fetch(`${apiBase}/api/v1${path}`, { ...init, headers, credentials: "include" });
  } catch {
    throw new ApiError("NETWORK_ERROR", "连接失败，已保留本地内容，请稍后重试。", 0);
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    if (
      response.status === 401 && canRetry && csrfCookie() !== null &&
      !["/auth/login", "/auth/register", "/auth/refresh"].includes(path)
    ) {
      if (refreshInFlight === null) {
        refreshInFlight = refresh().finally(() => { refreshInFlight = null; });
      }
      await refreshInFlight;
      return request<T>(path, init, csrf, false);
    }
    const error = body as { code?: unknown; message?: unknown } | null;
    throw new ApiError(
      typeof error?.code === "string" ? error.code : "HTTP_ERROR",
      typeof error?.message === "string" ? error.message : `请求失败（${response.status}）。`,
      response.status,
    );
  }
  if (body === null) throw new ApiError("INVALID_RESPONSE", "服务端响应格式错误。", response.status);
  return body as T;
}

export async function requestStream(path: string, init: RequestInit = {}, canRetry = true): Promise<Response> {
  const token = csrfCookie();
  if (!token) throw new ApiError("CSRF_MISSING", "请求验证已失效，请重新登录。", 403);
  const headers = new Headers(init.headers);
  headers.set("Accept", "text/event-stream");
  headers.set("X-CSRF-Token", token);
  let response: Response;
  try {
    response = await fetch(`${apiBase}/api/v1${path}`, { ...init, headers, credentials: "include" });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError("NETWORK_ERROR", "连接失败，回答可从上次事件继续读取。", 0);
  }
  if (response.status === 401 && canRetry) {
    if (refreshInFlight === null) refreshInFlight = refresh().finally(() => { refreshInFlight = null; });
    await refreshInFlight;
    return requestStream(path, init, false);
  }
  if (!response.ok) {
    const error: unknown = await response.json().catch(() => null);
    const flat = error as { code?: unknown; message?: unknown } | null;
    throw new ApiError(
      typeof flat?.code === "string" ? flat.code : "HTTP_ERROR",
      typeof flat?.message === "string" ? flat.message : `请求失败（${response.status}）。`,
      response.status,
    );
  }
  return response;
}

export async function register(email: string, password: string): Promise<AccountProfile> {
  const response = await request<{ user: AccountProfile }>("/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  return response.user;
}

export async function login(email: string, password: string): Promise<AccountProfile> {
  const response = await request<{ user: AccountProfile }>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  return response.user;
}

export async function refresh(): Promise<AccountProfile> {
  const response = await request<{ user: AccountProfile }>("/auth/refresh", { method: "POST", body: "{}" }, true);
  return response.user;
}

export async function logout(): Promise<void> {
  await request<{ loggedOut: boolean }>("/auth/logout", { method: "POST", body: "{}" }, Boolean(csrfCookie()));
}

export async function me(): Promise<AccountProfile> {
  const response = await request<{ user: AccountProfile }>("/auth/me");
  return response.user;
}

export async function listSessions(): Promise<LearningSessionSummary[]> {
  const response = await request<{ items: LearningSessionSummary[] }>("/sessions?limit=20");
  if (!Array.isArray(response.items)) throw new ApiError("INVALID_RESPONSE", "学习记录格式错误。", 200);
  return response.items;
}

export async function createSession(knowledgeNodeId: string, idempotencyKey: string): Promise<string> {
  const response = await request<{ id: string; status: string }>(
    "/sessions",
    {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify({ knowledgeNodeId }),
    },
    true,
  );
  return response.id;
}

export async function getSession(sessionId: string): Promise<LearningSessionDetail> {
  return request<LearningSessionDetail>(`/sessions/${encodeURIComponent(sessionId)}`);
}

export async function getReplay(sessionId: string, cursor?: string): Promise<ReplayPage> {
  const query = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
  const response = await request<ReplayPage>(`/sessions/${encodeURIComponent(sessionId)}/replay${query}`);
  if (!Array.isArray(response.items) || !(typeof response.nextCursor === "string" || response.nextCursor === null)) {
    throw new ApiError("INVALID_RESPONSE", "回放记录格式错误。", 200);
  }
  return response;
}

export async function sendEvents(sessionId: string, events: unknown[]): Promise<{
  ackedEventIds: string[];
  highestContiguousSequence: number;
  missingRanges: { from: number; to: number }[];
}> {
  return request(
    `/sessions/${encodeURIComponent(sessionId)}/events/batch`,
    { method: "POST", body: JSON.stringify({ events }) },
    true,
  );
}

export function safeReturnPath(candidate: string | null): string {
  if (!candidate || !candidate.startsWith("/") || candidate.startsWith("//")) return "/learn";
  if (candidate.includes("\\") || candidate.includes("\u0000")) return "/learn";
  return candidate;
}
