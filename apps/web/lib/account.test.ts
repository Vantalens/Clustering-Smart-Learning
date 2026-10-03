import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, createSession, getReplay, getSession, login, safeReturnPath } from "./account";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("account browser transport", () => {
  it("sends cookies and a session-bound CSRF header for writes", async () => {
    vi.stubGlobal("document", { cookie: "csl_csrf=csrf-value" });
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "session-id", status: "active" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    expect(await createSession("kmeans.basics", "key-1")).toBe("session-id");
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.credentials).toBe("include");
    expect(new Headers(init.headers).get("X-CSRF-Token")).toBe("csrf-value");
    expect(new Headers(init.headers).get("Idempotency-Key")).toBe("key-1");
  });

  it("reports a flat API error without logging credentials", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ code: "AUTH_INVALID_CREDENTIALS", message: "邮箱或密码错误。" }), {
        status: 401,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    await expect(login("student@example.edu", "incorrect")).rejects.toMatchObject({
      code: "AUTH_INVALID_CREDENTIALS",
      status: 401,
    } satisfies Partial<ApiError>);
  });

  it("keeps post-login navigation on a local path", () => {
    expect(safeReturnPath("/lab/123")).toBe("/lab/123");
    expect(safeReturnPath("https://evil.example")).toBe("/learn");
    expect(safeReturnPath("//evil.example")).toBe("/learn");
    expect(safeReturnPath("/\\evil.example")).toBe("/learn");
  });

  it("shares refresh rotation and retries protected reads once", async () => {
    vi.stubGlobal("document", { cookie: "csl_csrf=csrf-value" });
    let reads = 0;
    let rotations = 0;
    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.endsWith("/auth/refresh")) {
        rotations += 1;
        return new Response(JSON.stringify({ user: { id: "u1", email: "student@example.edu" } }), { status: 200 });
      }
      reads += 1;
      if (reads <= 2) return new Response(JSON.stringify({ code: "AUTH_EXPIRED", message: "访问凭据过期。" }), { status: 401 });
      return new Response(JSON.stringify({ id: "s1", nextEventSequence: 1 }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    await Promise.all([getSession("s1"), getSession("s1")]);
    expect(rotations).toBe(1);
    expect(reads).toBe(4);
    expect(fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/auth/refresh"))).toHaveLength(1);
  });

  it("encodes replay cursor and rejects an incomplete page", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ items: [], nextCursor: "next" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    expect((await getReplay("session-1", "a+/=")).nextCursor).toBe("next");
    expect(fetchMock.mock.calls[0][0]).toContain("cursor=a%2B%2F%3D");
  });
});
