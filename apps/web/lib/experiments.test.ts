import { afterEach, describe, expect, it, vi } from "vitest";

import validContracts from "../../../packages/contracts/fixtures/valid-public-contracts.json";
import {
  ExperimentApiError,
  getExperiment,
  initializeExperiment,
  stepExperiment,
} from "./experiments";

afterEach(() => vi.unstubAllGlobals());

describe("experiment HTTP client", () => {
  it("keeps the caller's idempotency key and validates the returned snapshot", async () => {
    const snapshotFixture = {
      ...validContracts.experimentSnapshot,
      frames: validContracts.experimentSnapshot.frames.map((frame) => ({
        ...frame,
        payload: {
          phase: "initialized", iteration: 0,
          centers: [
            { id: "c1", x: -1.5, y: 0.5, sourcePointId: "p1" },
            { id: "c2", x: 1.5, y: -0.5, sourcePointId: "p2" },
          ],
        },
      })),
    };
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify(snapshotFixture), { status: 200 },
    ));
    vi.stubGlobal("fetch", fetchMock);

    const snapshot = await initializeExperiment({
      sessionId: validContracts.experimentSnapshot.sessionId,
      dataset: validContracts.experimentSnapshot.dataset,
      preprocessVersion: "none-v1",
      randomSeed: 7,
      configuration: { k: 2, initialization: "kmeans++", maxIterations: 20, tolerance: 0.0001 },
    }, "retry-key");

    expect(snapshot.experimentId).toBe(validContracts.experimentSnapshot.experimentId);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/api/v1/experiments/initialize");
    expect(init.credentials).toBe("include");
    expect(new Headers(init.headers).get("Idempotency-Key")).toBe("retry-key");
  });

  it("reports version conflicts without accepting stale or malformed frames", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({
      code: "EXPERIMENT_VERSION_CONFLICT", message: "实验版本已变化。",
    }), { status: 409 })));
    await expect(stepExperiment(validContracts.experimentSnapshot.experimentId, 1)).rejects.toMatchObject({
      status: 409, code: "EXPERIMENT_VERSION_CONFLICT",
    } satisfies Partial<ExperimentApiError>);

    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ frames: [] }), {
      status: 200,
    })));
    await expect(getExperiment(validContracts.experimentSnapshot.experimentId)).rejects.toMatchObject({
      code: "INVALID_RESPONSE",
    });
  });
});
