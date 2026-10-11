import { afterEach, describe, expect, it, vi } from "vitest";
import {
  isAssessmentAttempt,
  isAssessmentOutcome,
  isAssessmentTask,
  isLearningMap,
  isReviewPage,
} from "@clustering/contracts";
import valid from "../../../packages/contracts/fixtures/learning-valid.json";

import {
  completeAssessment,
  getAssessmentTask,
  getLearningMap,
  getReviews,
  startAssessment,
} from "./learning";

const task = {
  id: "kmeans-assignment-pilot",
  version: "program-v1",
  knowledgeNodeId: "kmeans.assignment",
  title: "预测一次 K-Means 分配",
  predictionPrompt: "p2 会分配给哪个中心？",
  predictionChoices: ["c1", "c2"],
  explanationPrompt: "哪条规则支持结果？",
  explanationChoices: ["nearest_center", "largest_cluster", "random_seed"],
  contentStatus: "program_verified",
} as const;
const attempt = {
  attemptId: "11111111-1111-4111-8111-111111111111",
  task,
  experimentId: "22222222-2222-4222-8222-222222222222",
  experimentVersion: 2,
  frameId: "33333333-3333-4333-8333-333333333333",
  result: { targetPointId: "p2", selectedCenterId: "c2", squaredDistances: { c1: 81, c2: 1 } },
  status: "awaiting_explanation",
} as const;
const outcome = {
  attemptId: attempt.attemptId,
  predictionScore: 1,
  explanationScore: 1,
  evidenceIds: [
    "44444444-4444-4444-8444-444444444444",
    "55555555-5555-4555-8555-555555555555",
  ],
  mastery: null,
  review: null,
} as const;

afterEach(() => vi.unstubAllGlobals());

describe("learning contracts and client", () => {
  it("accepts the same shared learning fixtures as Python", () => {
    expect(isLearningMap(valid.learningMap)).toBe(true);
    expect(isReviewPage(valid.reviewPage)).toBe(true);
    expect(isLearningMap({ ...valid.learningMap, nodes: [
      valid.learningMap.nodes[0], { ...valid.learningMap.nodes[1], prerequisiteIds: ["missing"] },
    ] })).toBe(false);
    expect(isLearningMap({ ...valid.learningMap, nodes: [
      valid.learningMap.nodes[0], { ...valid.learningMap.nodes[1], mastery: {
        ...valid.learningMap.nodes[1].mastery, lower: 0.95, upper: 0.9,
      } },
    ] })).toBe(false);
    expect(isReviewPage({ ...valid.reviewPage, items: [
      { ...valid.reviewPage.items[0], dueAt: "tomorrow" },
    ] })).toBe(false);
  });

  it("validates the assessment task, frozen run and evidence outcome", () => {
    expect(isAssessmentTask(task)).toBe(true);
    expect(isAssessmentAttempt(attempt)).toBe(true);
    expect(isAssessmentOutcome(outcome)).toBe(true);
    expect(isAssessmentAttempt({ ...attempt, result: { ...attempt.result, squaredDistances: { c1: -1 } } })).toBe(false);
    expect(isAssessmentOutcome({ ...outcome, predictionScore: 2 })).toBe(false);
  });

  it("reads verified map and encodes review cursor", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string) => new Response(
      JSON.stringify(url.includes("/learning-map") ? valid.learningMap : valid.reviewPage),
      { status: 200 },
    ));
    vi.stubGlobal("fetch", fetchMock);
    expect((await getLearningMap()).nodes[1].mastery?.lower).toBe(0.6);
    expect((await getReviews("a+/=", 1)).items).toHaveLength(1);
    expect(fetchMock.mock.calls[1][0]).toContain("cursor=a%2B%2F%3D");
  });

  it("rejects malformed service state", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ nodes: [] }), { status: 200 })));
    await expect(getLearningMap()).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
  });

  it("runs and completes the assessment through CSRF-protected requests", async () => {
    vi.stubGlobal("document", { cookie: "csl_csrf=test-token" });
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(task), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(attempt), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(outcome), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    expect((await getAssessmentTask(task.id)).version).toBe("program-v1");
    expect((await startAssessment(
      task.id,
      "66666666-6666-4666-8666-666666666666",
      "c2",
      "attempt-key",
    )).frameId).toBe(attempt.frameId);
    expect((await completeAssessment(attempt.attemptId, "nearest_center")).evidenceIds).toHaveLength(2);
    expect(fetchMock.mock.calls[1][1]?.headers.get("X-CSRF-Token")).toBe("test-token");
  });
});
