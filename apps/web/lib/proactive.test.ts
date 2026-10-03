import { describe, expect, it } from "vitest";
import { isProactiveIntervention } from "@clustering/contracts";

import { ProactiveSseDecoder } from "./proactive";

const sessionId = "80000000-0000-4000-8000-000000000001";
const candidate = {
  sequence: 2,
  candidateId: "80000000-0000-4000-8000-000000000002",
  sessionId,
  experimentId: "80000000-0000-4000-8000-000000000003",
  experimentVersion: 2,
  ruleCode: "repeated_reset",
  prompt: "要不要比较这两次运行？",
  evidenceEventIds: [
    "80000000-0000-4000-8000-000000000004",
    "80000000-0000-4000-8000-000000000005",
  ],
  expiresAt: "2026-10-03T23:00:00+00:00",
};

function block(value: object): string {
  return `id: 2\nevent: intervention\ndata: ${JSON.stringify(value)}\n\n`;
}

describe("proactive SSE contract", () => {
  it("accepts split chunks, heartbeat and skipped expired candidate IDs", () => {
    const parser = new ProactiveSseDecoder(sessionId);
    const raw = `: heartbeat\n\n${block(candidate)}`;
    expect(parser.push(raw.slice(0, 20))).toEqual([]);
    expect(parser.push(raw.slice(20))).toEqual([candidate]);
    expect(parser.lastSequence).toBe(2);
    expect(parser.push(block(candidate))).toEqual([]);
    parser.finish();
    expect(isProactiveIntervention(candidate)).toBe(true);
  });

  it("rejects mismatched owner scope, malformed evidence and incomplete events", () => {
    const wrongScope = new ProactiveSseDecoder("80000000-0000-4000-8000-000000000099");
    expect(() => wrongScope.push(block(candidate))).toThrow("不匹配");
    const invalid = new ProactiveSseDecoder(sessionId);
    expect(() => invalid.push(block({ ...candidate, evidenceEventIds: [] }))).toThrow("不匹配");
    const incomplete = new ProactiveSseDecoder(sessionId);
    incomplete.push(block(candidate).slice(0, -1));
    expect(() => incomplete.finish()).toThrow("不完整");
  });
});
