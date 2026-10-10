import { describe, expect, it } from "vitest";
import { actionMatchesContext, type TutorContext } from "./tutorContext";
import type { TeachingAction } from "@clustering/contracts";

describe("teaching action context", () => {
  it("rejects another experiment with the same version and point, another frame and a draft", () => {
    const context: TutorContext = { algorithm: "kmeans", experimentId: "A", experimentVersion: 1,
      frameId: "f1", draft: false };
    const action: TeachingAction = { schemaVersion: 1, actionId: "action", experimentId: "A",
      experimentVersion: 1, frameId: "f1", executionMode: "automatic",
      action: { type: "highlight_points", pointIds: ["p1"] } };
    expect(actionMatchesContext(action, context)).toBe(true);
    expect(actionMatchesContext({ ...action, experimentId: "B" }, context)).toBe(false);
    expect(actionMatchesContext({ ...action, frameId: "f2" }, context)).toBe(false);
    expect(actionMatchesContext(action, { ...context, draft: true })).toBe(false);
    expect(actionMatchesContext({ ...action, experimentId: undefined }, context)).toBe(false);
  });
});
