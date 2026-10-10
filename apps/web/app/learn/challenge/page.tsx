"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import type {
  AssessmentAttempt,
  AssessmentOutcome,
  AssessmentTask,
} from "@clustering/contracts";

import { ApiError, createSession } from "@/lib/account";
import {
  completeAssessment,
  getAssessmentTask,
  startAssessment,
} from "@/lib/learning";

import styles from "./challenge.module.css";

const TASK_ID = "kmeans-assignment-pilot";

const explanationLabels = {
  nearest_center: "分配给平方距离最近的中心",
  largest_cluster: "分配给当前样本最多的簇",
  random_seed: "由随机种子直接决定每个点的标签",
} as const;

export default function ChallengePage() {
  const [task, setTask] = useState<AssessmentTask | null>(null);
  const [prediction, setPrediction] = useState<"c1" | "c2" | "">("");
  const [attempt, setAttempt] = useState<AssessmentAttempt | null>(null);
  const [explanation, setExplanation] = useState<keyof typeof explanationLabels | "">("");
  const [outcome, setOutcome] = useState<AssessmentOutcome | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const attemptKey = useRef<string | null>(null);

  useEffect(() => {
    getAssessmentTask(TASK_ID)
      .then(setTask)
      .catch((failure) => setError(
        failure instanceof ApiError ? failure.message : "评估任务加载失败。",
      ));
  }, []);

  async function runAssessment() {
    if (!prediction || busy) return;
    setBusy(true);
    setError("");
    if (!attemptKey.current) attemptKey.current = crypto.randomUUID();
    try {
      const sessionId = await createSession("kmeans.assignment", crypto.randomUUID());
      const created = await startAssessment(TASK_ID, sessionId, prediction, attemptKey.current);
      setAttempt(created);
      attemptKey.current = null;
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "固定实验运行失败，请重试。");
    } finally {
      setBusy(false);
    }
  }

  async function submitExplanation() {
    if (!attempt || !explanation || busy) return;
    setBusy(true);
    setError("");
    try {
      setOutcome(await completeAssessment(attempt.attemptId, explanation));
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "解释核验失败，请重试。");
    } finally {
      setBusy(false);
    }
  }

  function startRetest() {
    setPrediction("");
    setAttempt(null);
    setExplanation("");
    setOutcome(null);
    setError("");
    attemptKey.current = null;
  }

  return (
    <main className={styles.shell}>
      <Link href="/learn" className={styles.back}>← 返回学习空间</Link>
      <p className={styles.eyebrow}>程序核验学习闭环</p>
      <h1>{task?.title ?? "正在加载评估任务…"}</h1>
      <p className={styles.notice}>
        本任务答案、数据、中心和评分规则均固定为 program-v1；当前属于程序核验内容，正式课程发布仍需教师审核。
      </p>
      {error && <p role="alert" className={styles.error}>{error}</p>}

      {task && !attempt && (
        <section className={styles.card}>
          <span className={styles.step}>1 · 先预测</span>
          <h2>{task.predictionPrompt}</h2>
          <fieldset>
            <legend>提交预测后才会运行固定实验</legend>
            {task.predictionChoices.map((choice) => (
              <label key={choice}>
                <input
                  type="radio"
                  name="prediction"
                  value={choice}
                  checked={prediction === choice}
                  onChange={() => setPrediction(choice)}
                />
                中心 {choice}
              </label>
            ))}
          </fieldset>
          <button type="button" disabled={!prediction || busy} onClick={runAssessment}>
            {busy ? "正在运行…" : "提交预测并运行实验"}
          </button>
        </section>
      )}

      {attempt && (
        <section className={styles.card}>
          <span className={styles.step}>2 · 查看程序结果</span>
          <h2>点 {attempt.result.targetPointId} 被分配给 {attempt.result.selectedCenterId}</h2>
          <dl className={styles.metrics}>
            {Object.entries(attempt.result.squaredDistances).map(([center, distance]) => (
              <div key={center}><dt>到 {center} 的平方距离</dt><dd>{distance}</dd></div>
            ))}
          </dl>
          <p className={styles.saved}>固定实验及最终帧已保存，可从学习空间的最近记录进入回放。</p>
        </section>
      )}

      {attempt && !outcome && (
        <section className={styles.card}>
          <span className={styles.step}>3 · 再解释</span>
          <h2>{task?.explanationPrompt}</h2>
          <fieldset>
            <legend>解释会与冻结的程序结果一起核验</legend>
            {task?.explanationChoices.map((choice) => {
              const typed = choice as keyof typeof explanationLabels;
              return (
                <label key={choice}>
                  <input
                    type="radio"
                    name="explanation"
                    value={choice}
                    checked={explanation === choice}
                    onChange={() => setExplanation(typed)}
                  />
                  {explanationLabels[typed]}
                </label>
              );
            })}
          </fieldset>
          <button type="button" disabled={!explanation || busy} onClick={submitExplanation}>
            {busy ? "正在核验…" : "提交解释并生成学习证据"}
          </button>
        </section>
      )}

      {outcome && (
        <section className={styles.card} aria-live="polite">
          <span className={styles.step}>4 · 证据与复习</span>
          <h2>本次核验已完成</h2>
          <p>预测得分：{Math.round(outcome.predictionScore * 100)}%；解释得分：{Math.round(outcome.explanationScore * 100)}%。</p>
          <p>{outcome.mastery
            ? `掌握区间已更新为 ${Math.round(outcome.mastery.lower * 100)}%–${Math.round(outcome.mastery.upper * 100)}%。`
            : "证据仍不足，掌握区间没有更新。"}</p>
          <p>{outcome.review
            ? `已生成下一次复习安排：${new Date(outcome.review.dueAt).toLocaleString("zh-CN")}。`
            : "当前没有生成复习安排。"}</p>
          <div className={styles.actions}>
            <button type="button" onClick={startRetest}>立即再测</button>
            <Link href="/learn">查看知识地图与复习安排</Link>
          </div>
        </section>
      )}
    </main>
  );
}
