"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import {
  ApiError,
  createSession,
  listSessions,
  logout,
  me,
  type AccountProfile,
  type LearningSessionSummary,
} from "@/lib/account";
import { getLearningMap, getReviews } from "@/lib/learning";
import type { LearningMap, ReviewItem } from "@clustering/contracts";
import styles from "./learn.module.css";

export default function LearnPage() {
  const router = useRouter();
  const [user, setUser] = useState<AccountProfile | null>(null);
  const [sessions, setSessions] = useState<LearningSessionSummary[] | null>(null);
  const [learningMap, setLearningMap] = useState<LearningMap | null>(null);
  const [reviews, setReviews] = useState<ReviewItem[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [creating, setCreating] = useState(false);
  const createKey = useRef<string | null>(null);

  useEffect(() => {
    let active = true;
    me()
      .then(async (profile) => {
        if (!active) return;
        setUser(profile);
        const [recent, map, scheduled] = await Promise.allSettled([
          listSessions(), getLearningMap(), getReviews(),
        ]);
        if (!active) return;
        if (recent.status === "fulfilled") setSessions(recent.value);
        if (map.status === "fulfilled") setLearningMap(map.value);
        if (scheduled.status === "fulfilled") setReviews(scheduled.value.items);
        const failed = [recent, map, scheduled].find((result) => result.status === "rejected");
        if (failed?.status === "rejected") {
          setError(failed.reason instanceof ApiError ? failed.reason.message : "学习记录加载失败，请重试。");
        }
      })
      .catch((failure) => {
        if (active) setError(failure instanceof ApiError ? failure.message : "加载失败，请重试。");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  async function startSession() {
    if (creating) return;
    setCreating(true);
    setError("");
    if (!createKey.current) createKey.current = crypto.randomUUID();
    try {
      const sessionId = await createSession("kmeans.assignment", createKey.current);
      createKey.current = null;
      router.push(`/lab/${sessionId}`);
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "创建学习会话失败，请重试。");
    } finally {
      setCreating(false);
    }
  }

  async function signOut() {
    try {
      await logout();
      router.replace("/");
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "退出失败，请重试。");
    }
  }

  if (loading) return <main className={styles.shell}><p role="status">正在加载学习记录…</p></main>;
  if (!user) return (
    <main className={styles.shell}>
      <Link href="/" className={styles.back}>← 返回首页</Link>
      <h1>进入学习空间</h1>
      <p>登录后，你的实验和学习记录会保存在账号下。</p>
      {error && <p role="alert" className={styles.error}>{error}</p>}
      <div className={styles.actions}>
        <Link className={styles.primary} href="/login?returnTo=%2Flearn">登录</Link>
        <Link className={styles.secondary} href="/register">创建账号</Link>
      </div>
    </main>
  );

  return (
    <main className={styles.shell}>
      <header className={styles.header}>
        <div>
          <Link href="/" className={styles.back}>← 返回首页</Link>
          <p className={styles.eyebrow}>个人学习空间</p>
          <h1>继续探索聚类</h1>
          <p className={styles.muted}>{user.email}</p>
        </div>
        <div className={styles.sessionActions}>
          <Link href="/challenges">预测与对照任务</Link>
          <Link href="/settings/research">研究与隐私设置</Link>
          <button type="button" className={styles.textButton} onClick={signOut}>退出登录</button>
        </div>
      </header>
      {error && <p role="alert" className={styles.error}>{error}</p>}
      <section className={styles.hero}>
        <div>
          <h2>从一次可回放的实验开始</h2>
          <p>编辑二维数据，观察六种聚类算法；初始化后可在右侧 Tutor 就当前帧提问。</p>
        </div>
        <div className={styles.sessionActions}>
          <Link className={styles.secondary} href="/learn/challenge">完成核验挑战</Link>
          <button type="button" className={styles.primary} disabled={creating} onClick={startSession}>
            {creating ? "正在创建…" : "开始新实验"}
          </button>
        </div>
      </section>
      <section className={styles.section}>
        <div className={styles.sectionTitle}><h2>最近的学习</h2><span>{sessions?.length ?? "—"} 条</span></div>
        {sessions === null ? <p className={styles.empty}>学习记录暂时不可用，请稍后重试。</p> :
        sessions.length === 0 ? <p className={styles.empty}>还没有历史记录。开始实验后，你可以从这里继续。</p> : (
          <ul className={styles.sessionList}>
            {sessions.map((session) => (
              <li key={session.id}>
                <div>
                  <strong>{learningMap?.nodes.find((node) => node.id === session.knowledgeNodeId)?.label ?? session.knowledgeNodeId}</strong>
                  <small>{new Date(session.createdAt).toLocaleString("zh-CN")} · {session.status === "completed" ? "已完成" : "可继续"}</small>
                </div>
                <div className={styles.sessionActions}>
                  <Link href={`/history/${session.id}`}>查看回放</Link>
                  <Link href={`/lab/${session.id}`}>继续实验</Link>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className={styles.section}>
        <div className={styles.sectionTitle}><h2>知识地图</h2><span>课程目录待教育审核</span></div>
        <p className={styles.muted}>掌握区间仅由已核验证据的规则计算；目录与规则仍待教育审核。</p>
        {learningMap === null ? <p className={styles.empty}>知识地图暂时不可用，请稍后重试。</p> : <ol className={styles.nodeGrid}>
          {learningMap.nodes.map((node) => (
            <li key={node.id}>
              <strong>{node.label}</strong>
              <span>先修：{node.prerequisiteIds.map((id) =>
                learningMap.nodes.find((candidate) => candidate.id === id)?.label ?? id).join("、") || "起点"}</span>
              <em>{node.mastery === null ? "尚未评估" :
                `规则估计 ${Math.round(node.mastery.lower * 100)}%–${Math.round(node.mastery.upper * 100)}%`}</em>
            </li>
          ))}
        </ol>}
      </section>
      <section className={styles.section}>
        <div className={styles.sectionTitle}><h2>复习安排</h2><span>{reviews?.length ?? "—"} 条</span></div>
        {reviews === null ? <p className={styles.empty}>复习安排暂时不可用，请稍后重试。</p> :
        reviews.length === 0 ? <p className={styles.empty}>目前没有待复习项。获得多条核验证据后，这里会显示安排。</p> : (
          <ul className={styles.sessionList}>
            {reviews.map((review) => (
              <li key={review.id}>
                <div>
                  <strong>{learningMap?.nodes.find((node) => node.id === review.knowledgeNodeId)?.label ?? review.knowledgeNodeId}</strong>
                  <small>计划时间：{new Date(review.dueAt).toLocaleString("zh-CN")}</small>
                </div>
                {review.knowledgeNodeId === "kmeans.assignment" ?
                  <Link href="/learn/challenge">开始复习与再测</Link> :
                  <span>对应挑战审核完成后开放</span>}
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
