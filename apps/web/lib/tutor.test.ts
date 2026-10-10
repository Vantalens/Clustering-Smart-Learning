import { describe, expect, it } from "vitest";
import fixtures from "../../../packages/contracts/fixtures/valid-public-contracts.json";
import { isTeachingAction } from "@clustering/contracts";
import { teachingActionMatchesFrame, tutorTurnPayload, TutorSseDecoder } from "./tutor";

const turnId = fixtures.tutorStreamEvents[0].turnId;

function block(event: (typeof fixtures.tutorStreamEvents)[number]): string {
  return `id: ${event.sequence}\nevent: ${event.type}\ndata: ${JSON.stringify(event)}\n\n`;
}

describe("Tutor SSE parser", () => {
  it("accepts chunks split across event boundaries and resumes by sequence", () => {
    const parser = new TutorSseDecoder(turnId);
    const raw = fixtures.tutorStreamEvents.map(block).join("");
    const first = parser.push(raw.slice(0, 7));
    const second = parser.push(raw.slice(7));
    parser.finish();
    expect(first).toEqual([]);
    expect(second).toHaveLength(fixtures.tutorStreamEvents.length);
    expect(parser.lastSequence).toBe(fixtures.tutorStreamEvents.length);
    const resumed = new TutorSseDecoder(turnId, 1);
    expect(resumed.push(raw)).toHaveLength(fixtures.tutorStreamEvents.length - 1);
  });

  it("rejects event gaps and a different turn", () => {
    const parser = new TutorSseDecoder(turnId);
    expect(() => parser.push(block(fixtures.tutorStreamEvents[1]))).toThrow("缺口");
    const wrongTurn = new TutorSseDecoder("80000000-0000-4000-8000-000000000001");
    expect(() => wrongTurn.push(block(fixtures.tutorStreamEvents[0]))).toThrow("不匹配");
  });

  it("rejects an incomplete final event", () => {
    const parser = new TutorSseDecoder(turnId);
    parser.push(block(fixtures.tutorStreamEvents[0]).slice(0, -1));
    expect(() => parser.finish()).toThrow("不完整");
  });

  it("includes the exact visible frame in a turn request", () => {
    const conversationId = "80000000-0000-4000-8000-000000000001";
    const experimentId = "80000000-0000-4000-8000-000000000002";
    const frameId = "80000000-0000-4000-8000-000000000003";

    expect(tutorTurnPayload(
      conversationId, "解释当前帧", experimentId, 2, frameId,
    )).toEqual({
      conversationId,
      studentMessage: "解释当前帧",
      experimentId,
      experimentVersion: 2,
      frameId,
    });
  });

  it("matches teaching actions by experiment, version, and frame identity", () => {
    const action: unknown = fixtures.teachingActions[0];
    if (!isTeachingAction(action)) throw new Error("fixture action is invalid");
    const frame = {
      experimentId: action.experimentId,
      experimentVersion: action.experimentVersion,
      frameId: action.frameId,
    };

    expect(teachingActionMatchesFrame(action, frame)).toBe(true);
    expect(teachingActionMatchesFrame(action, {
      ...frame, experimentId: "20000000-0000-4000-8000-000000000002",
    })).toBe(false);
    expect(teachingActionMatchesFrame(action, {
      ...frame, frameId: "10000000-0000-4000-8000-000000000002",
    })).toBe(false);
    expect(teachingActionMatchesFrame(action, null)).toBe(false);
  });
});
