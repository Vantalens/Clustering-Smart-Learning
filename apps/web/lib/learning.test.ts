import { afterEach, describe, expect, it, vi } from "vitest";
import { isLearningMap, isReviewPage } from "@clustering/contracts";
import valid from "../../../packages/contracts/fixtures/learning-valid.json";

import { getLearningMap, getReviews } from "./learning";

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
});
