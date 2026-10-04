import { afterEach, describe, expect, it, vi } from "vitest";
import { getResearchConsent, putResearchConsent, requestDataDeletion } from "./research";

afterEach(() => vi.unstubAllGlobals());

describe("research browser contract", () => {
  it("sends CSRF and an explicit confirmation for a deletion request", async () => {
    vi.stubGlobal("document", { cookie: "csl_csrf=synthetic-csrf" });
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      requestId: "10000000-0000-4000-8000-000000000001", status: "received",
    }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await requestDataDeletion("synthetic-key");
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.credentials).toBe("include");
    expect(new Headers(init.headers).get("X-CSRF-Token")).toBe("synthetic-csrf");
    expect(new Headers(init.headers).get("Idempotency-Key")).toBe("synthetic-key");
    expect(JSON.parse(String(init.body))).toEqual({ scope: "account_and_learning_data", confirm: true });
  });

  it("uses PUT for consent and rejects malformed state", async () => {
    vi.stubGlobal("document", { cookie: "csl_csrf=synthetic-csrf" });
    const fetchMock = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({
      status: "withdrawn", textVersion: "1.0", effectiveAt: "2026-10-03T00:00:00Z", enabled: false,
    }), { status: 200 })).mockResolvedValueOnce(new Response(JSON.stringify({
      status: "something_else", textVersion: "1.0", effectiveAt: null, enabled: false,
    }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    expect((await putResearchConsent("withdrawn", "1.0")).status).toBe("withdrawn");
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.method).toBe("PUT");
    await expect(getResearchConsent()).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
  });
});
