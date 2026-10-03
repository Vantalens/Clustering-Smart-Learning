import { afterEach, describe, expect, it, vi } from "vitest";

import { LearningEventQueue } from "./eventSync";

class MemoryStorage {
  private readonly data = new Map<string, string>();
  getItem(key: string): string | null { return this.data.get(key) ?? null; }
  setItem(key: string, value: string): void { this.data.set(key, value); }
}

const sessionId = "11111111-1111-4111-8111-111111111111";
const viewState = {
  route: "/lab/demo",
  visible: true,
  focusedPanel: null,
  selectedObjectIds: [],
  animationState: "idle" as const,
  typing: false,
};

afterEach(() => vi.unstubAllGlobals());

describe("offline semantic event queue", () => {
  it("removes only server-acknowledged events and preserves sequence gaps", async () => {
    let nextId = 1;
    vi.stubGlobal("crypto", {
      randomUUID: () => `00000000-0000-4000-8000-${String(nextId++).padStart(12, "0")}`,
    });
    const storage = new MemoryStorage();
    const sender = vi.fn();
    const queue = new LearningEventQueue("user-a", sessionId, storage, sender);
    queue.setServerNextSequence(5);
    const first = queue.enqueue({ eventType: "metric.viewed", target: "sse", payload: {}, experimentVersion: 1, viewState, source: "student" });
    const second = queue.enqueue({ eventType: "metric.viewed", target: "sse", payload: {}, experimentVersion: 1, viewState, source: "student" });
    expect([first.sequence, second.sequence]).toEqual([5, 6]);
    sender.mockResolvedValueOnce({ ackedEventIds: [first.eventId], highestContiguousSequence: 5, missingRanges: [{ from: 6, to: 6 }] });
    await queue.flush();
    expect(queue.pendingCount).toBe(1);
    sender.mockResolvedValueOnce({ ackedEventIds: [second.eventId], highestContiguousSequence: 6, missingRanges: [] });
    await queue.flush();
    expect(queue.pendingCount).toBe(0);
  });

  it("keeps offline data on network failure and separates account queues", async () => {
    vi.stubGlobal("crypto", { randomUUID: () => "00000000-0000-4000-8000-000000000003" });
    const storage = new MemoryStorage();
    const sender = vi.fn().mockRejectedValue(new Error("offline"));
    const first = new LearningEventQueue("user-a", sessionId, storage, sender);
    first.enqueue({ eventType: "metric.viewed", target: null, payload: {}, experimentVersion: null, viewState, source: "student" });
    await expect(first.flush()).rejects.toThrow("offline");
    expect(first.pendingCount).toBe(1);
    expect(new LearningEventQueue("user-b", sessionId, storage, sender).pendingCount).toBe(0);
    expect(() => first.setServerNextSequence(9)).toThrow("序号发生冲突");
    expect(first.pendingCount).toBe(1);
  });
});
