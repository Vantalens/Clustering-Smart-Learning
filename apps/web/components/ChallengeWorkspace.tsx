"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { ExperimentSnapshotExport } from "@clustering/contracts";
import { createSession } from "@/lib/account";
import { abandonChallenge, getAttempt, getChallenges, runChallenge, startChallenge, submitChallenge,
  type ActiveAssessment, type ChallengeAttempt, type ChallengeItem } from "@/lib/challenges";
import styles from "./challenge.module.css";

const answers = [{ value: "yes", label: "是" }, { value: "no", label: "否" },
  { value: "insufficient", label: "暂时证据不足" }] as const;
type Answer = typeof answers[number]["value"];

function SnapshotSide({ snapshot, name }: { snapshot: ExperimentSnapshotExport; name: string }) {
  const [index, setIndex] = useState(snapshot.frames.length - 1);
  const frame = snapshot.frames[Math.min(index, snapshot.frames.length - 1)];
  const xs = snapshot.dataset.points.map((point) => point.x);
  const ys = snapshot.dataset.points.map((point) => point.y);
  const minX = Math.min(...xs), minY = Math.min(...ys);
  const spanX = Math.max(...xs) - minX || 1, spanY = Math.max(...ys) - minY || 1;
  return <section className={styles.side} aria-label={`${name}对照实验`}>
    <h2>{name} · {snapshot.algorithm}</h2>
    <p>实验版本 {snapshot.version} · {String(frame.payload.phase)}</p>
    <svg viewBox="0 0 400 250" role="img" aria-label={`${name}固定数据集`}>
      {snapshot.dataset.points.map((point) => <g key={point.id}>
        <circle cx={25 + (point.x - minX) / spanX * 350}
          cy={225 - (point.y - minY) / spanY * 200} r={5} fill="#2563eb" />
        <text x={32 + (point.x - minX) / spanX * 350}
          y={222 - (point.y - minY) / spanY * 200}>{point.id}</text>
      </g>)}
    </svg>
    <label>回放第 {index + 1}/{snapshot.frames.length} 帧
      <input type="range" min={0} max={snapshot.frames.length - 1} value={index}
        onChange={(event) => setIndex(Number(event.target.value))} />
    </label>
    <dl>{Object.entries(frame.payload).filter(([, value]) => typeof value === "number")
      .map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{String(value)}</dd></div>)}</dl>
    <details><summary>核对当前帧的分组、概率与证据</summary>
      <pre>{JSON.stringify(frame.payload, null, 2)}</pre>
    </details>
    <small>帧引用：{frame.frameId}</small>
  </section>;
}

export function ChallengeWorkspace({ attemptId }: { attemptId?: string }) {
  const router = useRouter();
  const [items, setItems] = useState<ChallengeItem[] | null>(null);
  const [attempt, setAttempt] = useState<ChallengeAttempt | null>(null);
  const [activeAssessment, setActiveAssessment] = useState<ActiveAssessment | null>(null);
  const [choice, setChoice] = useState(0);
  const [prediction, setPrediction] = useState<Answer>("insufficient");
  const [mode, setMode] = useState<"practice" | "assessment">("practice");
  const [conclusion, setConclusion] = useState<Answer>("insufficient");
  const [explanation, setExplanation] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pendingStart = useRef<{ signature: string; key: string; sessionId?: string } | null>(null);

  useEffect(() => {
    let active = true;
    const load = attemptId ? getAttempt(attemptId).then((value) => { if (active) setAttempt(value); }) :
      getChallenges().then((value) => { if (active) {
        setItems(value.items); setActiveAssessment(value.activeAssessment);
      } });
    void load.catch((failure) => { if (active) setError(String(failure.message)); });
    return () => { active = false; };
  }, [attemptId]);

  async function perform(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true); setError("");
    try { await action(); } catch (failure) {
      setError(failure instanceof Error ? failure.message : "操作失败，请重试。");
    } finally { setBusy(false); }
  }

  const task = items?.[choice];
  return <main className={styles.shell}>
    <Link href="/learn">← 返回学习空间</Link>
    <h1>预测、对照与再测</h1>
    <p>先保存判断，再观察两侧实验并用帧证据解释。程序只核验结构化结论；文字解释保留给实际审核人评分。</p>
    {error && <p role="alert" className={styles.error}>{error}</p>}
    {!attemptId && activeAssessment && <section className={styles.card} aria-label="未完成测评">
      <h2>你有一个未完成测评</h2>
      <p>{activeAssessment.caseId} · Tutor 将在完成或放弃测评后恢复。</p>
      <Link href={`/challenges/${activeAssessment.attemptId}`}>继续未完成测评</Link>
      <button type="button" disabled={busy} onClick={() => void perform(async () => {
        await abandonChallenge(activeAssessment.attemptId);
        const catalog = await getChallenges();
        setItems(catalog.items); setActiveAssessment(catalog.activeAssessment);
      })}>放弃未完成测评并恢复 Tutor</button>
    </section>}
    {!attemptId && items === null && !error && <p role="status">正在读取任务…</p>}
    {!attemptId && !activeAssessment && items?.length === 0 && <section className={styles.card}>
      <h2>等待教学内容审核</h2><p>真实审核资料导入后，课程任务会在这里开放。实验与基于帧事实的 Tutor 仍可使用。</p>
      <Link href="/learn">开始实验</Link>
    </section>}
    {!attemptId && !activeAssessment && task && <section className={styles.card}>
      {task.contentStatus === "synthetic" && <p className={styles.notice}>合成审核演练 · 尚未通过教师审核，不代表正式测评或学习效果。</p>}
      <label>选择对照任务<select value={choice} onChange={(event) => setChoice(Number(event.target.value))}>
        {items?.map((item, index) => <option key={`${item.releaseId}:${item.caseId}`} value={index}>{item.caseId} · {item.title}</option>)}
      </select></label>
      <h2>{task.predictionPrompt}</h2>
      <label>运行前的预测<select value={prediction} onChange={(event) => setPrediction(event.target.value as Answer)}>
        {answers.map((answer) => <option key={answer.value} value={answer.value}>{answer.label}</option>)}
      </select></label>
      <label>任务模式<select value={mode} onChange={(event) => setMode(event.target.value as typeof mode)}>
        <option value="practice">练习</option><option value="assessment">无辅助再测（关闭 Tutor）</option>
      </select></label>
      <ul>{task.rubric.map((rule) => <li key={rule}>{rule}</li>)}</ul>
      <button type="button" disabled={busy} onClick={() => void perform(async () => {
        const signature = JSON.stringify([task.releaseId, task.caseId, mode, prediction]);
        if (pendingStart.current?.signature !== signature) pendingStart.current = { signature, key: crypto.randomUUID() };
        const pending = pendingStart.current;
        pending.sessionId ??= await createSession(task.nodeId, `challenge-session:${pending.key}`);
        const id = await startChallenge({ sessionId: pending.sessionId, releaseId: task.releaseId,
          caseId: task.caseId, mode, prediction }, `challenge-start:${pending.key}`);
        router.push(`/challenges/${id}`);
      })}>保存预测并进入任务</button>
    </section>}
    {attempt && <>
      <section className={styles.card}>
        <h2>{attempt.caseId} · {attempt.mode === "assessment" ? "无辅助再测" : "练习"}</h2>
        {attempt.contentStatus === "synthetic" && <p className={styles.notice}>合成审核演练 · 尚未通过教师审核，不代表正式测评或学习效果。</p>}
        {attempt.contentStatus === "retired" && <p className={styles.notice}>此内容版本已撤回，保留历史记录供核对。</p>}
        <p>{attempt.predictionPrompt}</p>
        <ul>{attempt.rubric.map((rule) => <li key={rule}>{rule}</li>)}</ul>
        <p>预测已冻结：{answers.find((item) => item.value === attempt.prediction)?.label}。</p>
        {attempt.mode === "assessment" && attempt.status !== "completed" && attempt.status !== "abandoned" &&
          <p role="status" className={styles.notice}>服务端已关闭此账号的 Tutor；提交答案或退出测评后恢复。</p>}
        {attempt.status === "predicted" && <button type="button" disabled={busy} onClick={() => void perform(async () => {
          setAttempt(await runChallenge(attempt.attemptId));
        })}>运行两侧实验</button>}
      </section>
      {attempt.result && <div className={styles.sides}>
        <SnapshotSide snapshot={attempt.result.left} name="左侧" />
        <SnapshotSide snapshot={attempt.result.right} name="右侧" />
      </div>}
      {attempt.status === "running" && attempt.result && <section className={styles.card}>
        <label>观察后的结论<select value={conclusion} onChange={(event) => setConclusion(event.target.value as Answer)}>
          {answers.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
        </select></label>
        <label>你的解释<textarea rows={5} maxLength={2000} value={explanation}
          onChange={(event) => setExplanation(event.target.value)} placeholder="说明控制变量，并结合两侧完成帧解释结果。" /></label>
        <p>提交会引用两侧完成帧，并保存原答案、程序核验和评分依据。</p>
        <button type="button" disabled={busy || !explanation.trim()} onClick={() => void perform(async () => {
          setAttempt(await submitChallenge(attempt.attemptId, conclusion, explanation,
            [attempt.result!.left.frames.at(-1)!.frameId, attempt.result!.right.frames.at(-1)!.frameId]));
        })}>提交解释与证据</button>
      </section>}
      {attempt.status === "completed" && <section className={styles.card} aria-label="核验结果">
        <h2>程序核验已保存</h2>
        <p>{Object.entries(attempt.submission?.programScores ?? {}).map(([key, value]) => `${key}: ${value}`).join(" · ")}</p>
        {attempt.mode === "assessment" && attempt.submission?.transferEligible === false &&
          <p>这道题已经尝试过。本次记录为无辅助复习，不计为新案例迁移。</p>}
        <p>文字解释待人工评分。规则区间是启发式估计，不能视为统计置信区间或教学有效性结论。</p>
        <Link href="/challenges">选择另一个任务进行无辅助迁移</Link>
      </section>}
      {attempt.status !== "completed" && attempt.status !== "abandoned" && <button type="button" disabled={busy}
        onClick={() => void perform(async () => { setAttempt(await abandonChallenge(attempt.attemptId)); })}>退出本次任务</button>}
      {attempt.status === "abandoned" && <p role="status">任务已退出，Tutor 已恢复。</p>}
    </>}
  </main>;
}
