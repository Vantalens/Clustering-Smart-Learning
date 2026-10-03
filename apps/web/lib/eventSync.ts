import { isLearningEvent, type JsonObject, type LearningEvent, type ViewState } from "@clustering/contracts";

import { sendEvents } from "./account";

interface QueueState {
  nextSequence: number;
  events: LearningEvent[];
}

interface Ack {
  ackedEventIds: string[];
  highestContiguousSequence: number;
  missingRanges: { from: number; to: number }[];
}

export class LearningEventQueue {
  private readonly key: string;
  private sending = false;

  constructor(
    readonly userId: string,
    readonly sessionId: string,
    private readonly storage: Pick<Storage, "getItem" | "setItem">,
    private readonly sender: (sessionId: string, events: LearningEvent[]) => Promise<Ack> = sendEvents,
  ) {
    this.key = `csl-events:v1:${userId}:${sessionId}`;
  }

  private read(): QueueState {
    const raw = this.storage.getItem(this.key);
    if (!raw) return { nextSequence: 1, events: [] };
    let value: unknown;
    try { value = JSON.parse(raw); } catch { throw new Error("本地事件队列格式错误；请保留浏览器数据并联系维护者。"); }
    if (
      typeof value !== "object" || value === null ||
      !Number.isSafeInteger((value as QueueState).nextSequence) ||
      (value as QueueState).nextSequence < 1 ||
      !Array.isArray((value as QueueState).events) ||
      !(value as QueueState).events.every(isLearningEvent)
    ) {
      throw new Error("本地事件队列格式错误；请保留浏览器数据并联系维护者。");
    }
    return value as QueueState;
  }

  private write(state: QueueState): void {
    this.storage.setItem(this.key, JSON.stringify(state));
  }

  get pendingCount(): number {
    return this.read().events.length;
  }

  setServerNextSequence(sequence: number): void {
    if (!Number.isSafeInteger(sequence) || sequence < 1) throw new Error("服务端事件序号无效。");
    const state = this.read();
    if (state.events.length > 0 && state.nextSequence < sequence) {
      throw new Error("离线事件与其他设备的序号发生冲突，已保留本地队列。");
    }
    state.nextSequence = Math.max(state.nextSequence, sequence);
    this.write(state);
  }

  enqueue(input: {
    eventType: string;
    target: string | null;
    payload: JsonObject;
    experimentVersion: number | null;
    viewState: ViewState;
    source: "student" | "system";
  }): LearningEvent {
    const state = this.read();
    const event: LearningEvent = {
      schemaVersion: 1,
      eventId: crypto.randomUUID(),
      sessionId: this.sessionId,
      sequence: state.nextSequence,
      clientTime: new Date().toISOString(),
      ...input,
    };
    if (!isLearningEvent(event)) throw new Error("事件内容不符合公共契约，未加入上传队列。");
    state.events.push(event);
    state.nextSequence += 1;
    this.write(state);
    return event;
  }

  async flush(): Promise<Ack | null> {
    if (this.sending) return null;
    const state = this.read();
    if (state.events.length === 0) return null;
    this.sending = true;
    try {
      const batch = state.events.slice(0, 10);
      const ack = await this.sender(this.sessionId, batch);
      if (!Array.isArray(ack.ackedEventIds) || !ack.ackedEventIds.every((id) => batch.some((event) => event.eventId === id))) {
        throw new Error("服务端确认内容与待上传事件不一致，本地队列已保留。");
      }
      const accepted = new Set(ack.ackedEventIds);
      const latest = this.read();
      latest.events = latest.events.filter((event) => !accepted.has(event.eventId));
      this.write(latest);
      return ack;
    } finally {
      this.sending = false;
    }
  }

  start(onStatus: (pending: number, error?: string) => void): () => void {
    let active = true;
    const flush = () => {
      if (!active || !navigator.onLine) return;
      void this.flush()
        .then(() => { if (active) onStatus(this.pendingCount); })
        .catch((error) => { if (active) onStatus(this.pendingCount, String(error)); });
    };
    const timer = window.setInterval(flush, 2000);
    window.addEventListener("online", flush);
    flush();
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener("online", flush);
    };
  }
}
