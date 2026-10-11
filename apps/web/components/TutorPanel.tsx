"use client";

import { useEffect, useRef, useState } from "react";
import {
  isUuid, type InterventionResponse, type ProactiveIntervention,
  type TeachingAction, type TutorStreamEvent,
} from "@clustering/contracts";
import { ApiError, me } from "@/lib/account";
import {
  getProactiveSetting, putProactiveSetting, readInterventions, respondToIntervention,
} from "@/lib/proactive";
import {
  confirmTeachingAction, createConversation, createTurn, dismissTeachingAction,
  getMessages, readTutorEvents, regenerateTurn, stopTurn, type TutorMessage,
  teachingActionMatchesFrame, type TutorFrameContext,
} from "@/lib/tutor";
import styles from "./tutor.module.css";
import Link from "next/link";

interface PendingTurn { id: string; sequence: number }
interface PendingCreation {
  question: string;
  conversationId: string;
  experimentId: string;
  experimentVersion: number;
  frameId: string;
  key: string;
}
interface ActionCard { action: TeachingAction; status: "pending" | "confirmed" | "rejected" }

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "Tutor 请求失败，请稍后重试。";
}

function shouldPauseIntervention(): boolean {
  if (document.hidden || !navigator.onLine) return true;
  const focused = document.activeElement;
  return focused instanceof HTMLElement && focused.matches("input, textarea, select, [contenteditable='true']");
}

export function TutorPanel({ sessionId, activityBlocked, frameContext, onActionConfirmed }: {
  sessionId: string;
  activityBlocked: boolean;
  frameContext: TutorFrameContext | null;
  onActionConfirmed: (action: TeachingAction) => void;
}) {
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [scope, setScope] = useState<string | null>(null);
  const [messages, setMessages] = useState<TutorMessage[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [pending, setPending] = useState<PendingTurn | null>(null);
  const [lastTurnId, setLastTurnId] = useState<string | null>(null);
  const [citations, setCitations] = useState<Record<string, string[]>>({});
  const [actions, setActions] = useState<ActionCard[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [proactiveEnabled, setProactiveEnabled] = useState(false);
  const [proactiveReady, setProactiveReady] = useState(false);
  const [proactiveBusy, setProactiveBusy] = useState(false);
  const [proactiveError, setProactiveError] = useState<string | null>(null);
  const [intervention, setIntervention] = useState<ProactiveIntervention | null>(null);
  const [proactiveNote, setProactiveNote] = useState<string | null>(null);
  const proactiveSequence = useRef(0);
  const controller = useRef<AbortController | null>(null);
  const frameContextRef = useRef<TutorFrameContext | null>(frameContext);
  const pendingCreation = useRef<PendingCreation | null>(null);
  const pendingKey = scope ? `csl:tutor:pending:v1:${scope}:${sessionId}` : null;
  const creationKey = scope ? `csl:tutor:create:v1:${scope}:${sessionId}` : null;
  const proactiveCursorKey = scope ? `csl:observer:responded:v1:${scope}:${sessionId}` : null;

  useEffect(() => { frameContextRef.current = frameContext; }, [frameContext]);

  useEffect(() => {
    if (!isUuid(sessionId)) return;
    let active = true;
    void (async () => {
      try {
        const account = await me();
        const conversation = await createConversation(sessionId);
        const page = await getMessages(conversation);
        if (!active) return;
        setScope(account.id);
        setConversationId(conversation);
        setMessages(page.items);
        setNextCursor(page.nextCursor);
        const savedSequence = Number(window.sessionStorage.getItem(`csl:observer:responded:v1:${account.id}:${sessionId}`) ?? "0");
        if (Number.isSafeInteger(savedSequence) && savedSequence >= 0) proactiveSequence.current = savedSequence;
        try {
          const setting = await getProactiveSetting();
          if (active) { setProactiveEnabled(setting.enabled); setProactiveReady(true); }
        } catch (failure) {
          if (active) setProactiveError(errorText(failure));
        }
        const lastAnswer = [...page.items].reverse().find((item) => item.role === "assistant");
        if (lastAnswer) setLastTurnId(lastAnswer.turnId);
        const rawCreation = window.sessionStorage.getItem(`csl:tutor:create:v1:${account.id}:${sessionId}`);
        if (rawCreation) {
          try {
            const saved: unknown = JSON.parse(rawCreation);
            if (saved && typeof saved === "object" &&
                isUuid((saved as PendingCreation).experimentId) &&
                isUuid((saved as PendingCreation).frameId) &&
                isUuid((saved as PendingCreation).key) &&
                (saved as PendingCreation).conversationId === conversation) {
              pendingCreation.current = saved as PendingCreation;
              setInput((saved as PendingCreation).question);
            }
          } catch { window.sessionStorage.removeItem(`csl:tutor:create:v1:${account.id}:${sessionId}`); }
        }
        const raw = window.sessionStorage.getItem(`csl:tutor:pending:v1:${account.id}:${sessionId}`);
        if (raw) {
          try {
            const value: unknown = JSON.parse(raw);
            if (value && typeof value === "object" &&
                isUuid((value as PendingTurn).id) &&
                Number.isInteger((value as PendingTurn).sequence)) {
              const saved = value as PendingTurn;
              if (page.items.some((item) => item.turnId === saved.id && item.role === "assistant")) {
                setLastTurnId(saved.id);
                window.sessionStorage.removeItem(`csl:tutor:pending:v1:${account.id}:${sessionId}`);
              } else setPending(saved);
            }
          } catch { window.sessionStorage.removeItem(`csl:tutor:pending:v1:${account.id}:${sessionId}`); }
        }
      } catch (failure) {
        if (active) setError(errorText(failure));
      }
    })();
    return () => { active = false; controller.current?.abort(); };
  }, [sessionId]);

  useEffect(() => {
    if (!proactiveReady || !proactiveEnabled || !scope || intervention || activityBlocked ||
        busy || streaming || pending || input.trim() || !isUuid(sessionId)) return;
    let active = true;
    let reading = false;
    const controller = new AbortController();
    const poll = () => {
      if (!active || reading || shouldPauseIntervention()) return;
      reading = true;
      void readInterventions(sessionId, proactiveSequence.current, controller.signal)
        .then((events) => {
          if (!active) return;
          setProactiveError(null);
          if (!shouldPauseIntervention() && events.length > 0) setIntervention(events[0]);
        })
        .catch((failure) => {
          if (active && !controller.signal.aborted) setProactiveError(errorText(failure));
        })
        .finally(() => { reading = false; });
    };
    const timer = window.setInterval(poll, 10000);
    document.addEventListener("visibilitychange", poll);
    window.addEventListener("focus", poll);
    poll();
    return () => {
      active = false;
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", poll);
      window.removeEventListener("focus", poll);
    };
  }, [proactiveReady, proactiveEnabled, scope, sessionId, intervention, activityBlocked,
    busy, streaming, pending, input]);

  useEffect(() => {
    if (!intervention) return;
    const delay = Math.max(0, Date.parse(intervention.expiresAt) - Date.now());
    const timer = window.setTimeout(() => {
      proactiveSequence.current = Math.max(proactiveSequence.current, intervention.sequence);
      if (proactiveCursorKey) {
        window.sessionStorage.setItem(proactiveCursorKey, String(proactiveSequence.current));
      }
      setIntervention(null);
      setProactiveNote("这条提示已过期。");
    }, Math.min(delay, 2_147_483_647));
    return () => window.clearTimeout(timer);
  }, [intervention, proactiveCursorKey]);

  function recordProactiveResponse(sequence: number) {
    proactiveSequence.current = Math.max(proactiveSequence.current, sequence);
    if (proactiveCursorKey) window.sessionStorage.setItem(proactiveCursorKey, String(proactiveSequence.current));
    setIntervention(null);
  }

  async function changeProactiveSetting(enabled: boolean) {
    if (proactiveBusy) return;
    setProactiveBusy(true);
    setProactiveError(null);
    try {
      await putProactiveSetting(enabled);
      setProactiveEnabled(enabled);
      if (!enabled && intervention) recordProactiveResponse(intervention.sequence);
      setProactiveNote(enabled ? "已开启克制提示；仅根据已同步的操作事件生成候选。" : "已关闭主动提示。");
    } catch (failure) { setProactiveError(errorText(failure)); }
    finally { setProactiveBusy(false); }
  }

  async function decideIntervention(response: InterventionResponse) {
    if (!intervention || proactiveBusy) return;
    setProactiveBusy(true);
    setProactiveError(null);
    try {
      await respondToIntervention(sessionId, intervention.candidateId, response);
      recordProactiveResponse(intervention.sequence);
      if (response === "accepted") setProactiveNote("已记录你的选择。可以查看当前实验的关键证据，或自行向 Tutor 提问。");
      else setProactiveNote(null);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 409) {
        recordProactiveResponse(intervention.sequence);
        setProactiveNote("这条提示已过期。");
      } else setProactiveError(errorText(failure));
    } finally { setProactiveBusy(false); }
  }

  function savePending(value: PendingTurn | null) {
    setPending(value);
    if (!pendingKey) return;
    if (value) window.sessionStorage.setItem(pendingKey, JSON.stringify(value));
    else window.sessionStorage.removeItem(pendingKey);
  }

  async function connect(turn: PendingTurn) {
    if (streaming) return;
    const abort = new AbortController();
    controller.current = abort;
    setStreaming(true);
    setError(null);
    let lastSequence = turn.sequence;
    let completed = false;
    try {
      await readTutorEvents(turn.id, turn.sequence, (event: TutorStreamEvent) => {
        lastSequence = event.sequence;
        savePending({ id: turn.id, sequence: lastSequence });
        if (event.type === "text_delta") {
          setMessages((current) => {
            const previous = current.findIndex((message) => message.turnId === turn.id && message.role === "assistant");
            if (previous === -1) return [...current, {
              turnId: turn.id, role: "assistant", content: event.data.text,
              experimentVersion: event.experimentVersion ?? 1,
            }];
            return current.map((message, index) => index === previous ? {
              ...message, content: message.content + event.data.text,
            } : message);
          });
        } else if (event.type === "citation") {
          setCitations((current) => ({
            ...current,
            [turn.id]: [...(current[turn.id] ?? []), event.data.title ?? event.data.sourceId],
          }));
        } else if (event.type === "teaching_action") {
          const matchesCurrentFrame = teachingActionMatchesFrame(
            event.data.action, frameContextRef.current,
          );
          if (matchesCurrentFrame && event.data.action.executionMode === "automatic" &&
              event.data.action.action.type === "highlight_points") onActionConfirmed(event.data.action);
          if (!matchesCurrentFrame) {
            setError("教学动作属于另一个实验或历史帧，已拒绝在当前画布执行。");
          }
          setActions((current) => current.some((item) => item.action.actionId === event.data.action.actionId)
            ? current : [...current, {
              action: event.data.action,
              status: !matchesCurrentFrame ? "rejected" :
                event.data.action.executionMode === "automatic" ? "confirmed" : "pending",
            }]);
        } else if (event.type === "completed") {
          completed = true;
          setLastTurnId(turn.id);
        }
      }, abort.signal);
      if (completed) savePending(null);
      else savePending({ id: turn.id, sequence: lastSequence });
    } catch (failure) {
      if (!abort.signal.aborted) {
        savePending({ id: turn.id, sequence: lastSequence });
        setError(errorText(failure));
      }
    } finally {
      if (controller.current === abort) controller.current = null;
      setStreaming(false);
    }
  }

  async function ask() {
    const question = input.trim();
    if (!conversationId || !question || busy || streaming || pending) return;
    setBusy(true);
    setError(null);
    try {
      let creation = pendingCreation.current;
      if (!creation || creation.question !== question || creation.conversationId !== conversationId ||
          creation.experimentId !== frameContext?.experimentId || creation.frameId !== frameContext?.frameId ||
          creation.experimentVersion !== frameContext?.experimentVersion) {
        if (!frameContext) throw new Error("请先初始化实验并选择一个已确认帧，再向 Tutor 提问。");
        creation = {
          question, conversationId,
          experimentId: frameContext.experimentId,
          experimentVersion: frameContext.experimentVersion,
          frameId: frameContext.frameId,
          key: crypto.randomUUID(),
        };
        pendingCreation.current = creation;
        if (creationKey) window.sessionStorage.setItem(creationKey, JSON.stringify(creation));
      }
      const turnId = await createTurn(
        conversationId, question, creation.experimentId,
        creation.experimentVersion, creation.frameId, creation.key,
      );
      pendingCreation.current = null;
      if (creationKey) window.sessionStorage.removeItem(creationKey);
      setMessages((current) => current.some((item) => item.turnId === turnId && item.role === "student")
        ? current : [...current, {
        turnId, role: "student", content: question,
        experimentVersion: creation.experimentVersion,
      }]);
      setInput("");
      const turn = { id: turnId, sequence: 0 };
      savePending(turn);
      await connect(turn);
    } catch (failure) {
      if (!(failure instanceof ApiError && failure.code === "NETWORK_ERROR")) {
        pendingCreation.current = null;
        if (creationKey) window.sessionStorage.removeItem(creationKey);
      }
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  async function stop() {
    if (!pending) return;
    controller.current?.abort();
    try {
      await stopTurn(pending.id);
      setError("已请求停止。点击“继续回答”读取服务端保存的最终状态。");
    } catch (failure) { setError(errorText(failure)); }
  }

  async function regenerate() {
    if (!lastTurnId || pending || busy) return;
    setBusy(true);
    try {
      const turnId = await regenerateTurn(lastTurnId);
      const original = messages.find((item) => item.turnId === lastTurnId && item.role === "student");
      if (original) setMessages((current) => [...current, { ...original, turnId }]);
      const turn = { id: turnId, sequence: 0 };
      savePending(turn);
      await connect(turn);
    } catch (failure) { setError(errorText(failure)); }
    finally { setBusy(false); }
  }

  async function decide(card: ActionCard, confirm: boolean) {
    setError(null);
    try {
      if (confirm) {
        if (activityBlocked || !teachingActionMatchesFrame(card.action, frameContextRef.current)) {
          throw new Error("这条建议来自另一实验、帧或未提交草稿，请返回原画布或重新提问。");
        }
        const checked = await confirmTeachingAction(card.action.actionId, card.action.experimentVersion);
        if (!teachingActionMatchesFrame(checked, frameContextRef.current)) {
          setActions((current) => current.map((item) => item.action.actionId === card.action.actionId
            ? { ...item, status: "confirmed" } : item));
          setError("确认期间当前实验或帧已变化，建议已记录但未应用到画布。");
          return;
        }
        onActionConfirmed(checked);
      } else await dismissTeachingAction(card.action.actionId);
      setActions((current) => current.map((item) => item.action.actionId === card.action.actionId
        ? { ...item, status: confirm ? "confirmed" : "rejected" } : item));
    } catch (failure) { setError(errorText(failure)); }
  }

  if (!isUuid(sessionId)) return <aside className={styles.panel} aria-label="AI Tutor">
    <h2>AI Tutor</h2><p>登录并创建学习会话后，可以就当前实验帧提问。</p>
    <Link href="/learn">进入学习空间并启用 Tutor</Link>
  </aside>;

  return <aside className={styles.panel} aria-label="AI Tutor">
    <div className={styles.heading}><div><small>证据锚定 · Stub</small><h2>AI Tutor</h2></div><span>本地合成演示</span></div>
    <p className={styles.note}>{frameContext ?
      `实验版本 ${frameContext.experimentVersion} · 回答依据当前可见帧` :
      "初始化左侧实验后即可提问。当前未导入真实审核资料，回答限于可核验帧事实。"}</p>
    <p className={styles.note}>回答只引用当前实验帧和已审核内容；教学效果尚未验证。</p>
    <div className={styles.proactiveSetting}>
      <label htmlFor="proactive-enabled">
        <input id="proactive-enabled" type="checkbox" checked={proactiveEnabled}
          disabled={!proactiveReady || proactiveBusy}
          onChange={(event) => void changeProactiveSetting(event.target.checked)} />
        开启克制提示
      </label>
      <small>默认关闭。仅根据已同步的实验操作事件判断是否询问；不会自动修改实验。</small>
    </div>
    {proactiveError && <p className={styles.error} role="alert">{proactiveError}</p>}
    {proactiveNote && <p className={styles.note} role="status">{proactiveNote}</p>}
    {intervention && proactiveEnabled && <div className={styles.intervention} aria-live="polite">
      <small>可选的学习提示 · 来自 {intervention.evidenceEventIds.length} 条操作事件</small>
      <p>{intervention.prompt}</p>
      <div className={styles.buttons}>
        <button type="button" disabled={proactiveBusy} onClick={() => void decideIntervention("accepted")}>愿意看看</button>
        <button type="button" disabled={proactiveBusy} onClick={() => void decideIntervention("dismissed")}>暂不需要</button>
        <button type="button" disabled={proactiveBusy} onClick={() => void decideIntervention("ignored")}>忽略</button>
      </div>
    </div>}
    {error && <p className={styles.error} role="alert">{error}</p>}
    <div className={styles.messages} aria-live="polite">
      {messages.length === 0 && <p className={styles.empty}>先运行实验，再问一个具体问题，例如“这一步的中心为什么移动？”</p>}
      {messages.map((message) => <div className={message.role === "student" ? styles.student : styles.assistant}
        key={`${message.turnId}:${message.role}`}>
        <small>{message.role === "student" ? "你" : "Tutor"} · 实验版本 {message.experimentVersion}</small>
        <p>{message.content}</p>
        {(citations[message.turnId] ?? []).map((title, index) => <small key={`${title}:${index}`}>引用：{title}</small>)}
      </div>)}
      {nextCursor && <button type="button" onClick={() => {
        if (!conversationId) return;
        void getMessages(conversationId, nextCursor).then((page) => {
          setMessages((current) => [...current, ...page.items]);
          setNextCursor(page.nextCursor);
        }).catch((failure) => setError(errorText(failure)));
      }}>加载更多消息</button>}
    </div>
    {actions.map((card) => <div key={card.action.actionId} className={styles.action}>
      <strong>{card.action.executionMode === "confirmation_required" ? "参数建议" : "辅助显示"}</strong>
      {card.action.action.type === "suggest_parameter" ?
        <p>建议将 {card.action.action.name} 设为 {String(card.action.action.value)}。{card.action.action.reason}</p> :
        card.action.action.type === "highlight_points" ?
          <p>高亮目标：点 {card.action.action.pointIds.join("、")}（仅当前实验版本）。</p> :
          <p>显示当前帧指标：{card.action.action.type === "show_metric" ? card.action.action.metric : card.action.action.type}</p>}
      {card.action.executionMode === "confirmation_required" && card.status === "pending" && <div>
        <button type="button" onClick={() => void decide(card, true)}>确认到参数草稿</button>
        <button type="button" onClick={() => void decide(card, false)}>暂不采用</button>
      </div>}
      {card.status !== "pending" && <small>{card.status === "confirmed" ? "已确认" : "已拒绝"}</small>}
    </div>)}
    <label htmlFor="tutor-question">围绕当前实验提问</label>
    <small className={styles.note}>{frameContext
      ? `提问将绑定时间轴当前可见帧（实验版本 ${frameContext.experimentVersion}）。`
      : "当前是未提交草稿或尚无已确认帧；初始化实验后才能提问。"}</small>
    <textarea id="tutor-question" value={input} maxLength={2000} rows={3}
      onChange={(event) => setInput(event.target.value)} placeholder="例如：请增加 k，比较分组变化" />
    <div className={styles.buttons}>
      <button type="button" disabled={!conversationId || !frameContext || !input.trim() || busy || streaming || Boolean(pending)}
        onClick={() => void ask()}>发送问题</button>
      {pending && <button type="button" onClick={() => void (streaming ? stop() : connect(pending))}>
        {streaming ? "停止" : "继续回答"}
      </button>}
      {lastTurnId && !pending && <button type="button" disabled={busy} onClick={() => void regenerate()}>
        重新生成
      </button>}
    </div>
  </aside>;
}
