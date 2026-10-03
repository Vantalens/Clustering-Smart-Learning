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
import styles from "./learn.module.css";

const nodes = [
  { id: "distance.basics", label: "距离与相似性", prerequisite: "起点" },
  { id: "kmeans.assignment", label: "K-Means 分配", prerequisite: "距离与相似性" },
  { id: "kmeans.update", label: "K-Means 更新与收敛", prerequisite: "K-Means 分配" },
  { id: "dbscan.neighborhood", label: "DBSCAN 邻域", prerequisite: "距离与相似性" },
  { id: "dbscan.expansion", label: "密度可达与噪声", prerequisite: "DBSCAN 邻域" },
  { id: "agglomerative.linkage", label: "层次合并与切割", prerequisite: "距离与相似性" },
  { id: "gmm.responsibility", label: "GMM 概率归属", prerequisite: "K-Means 更新与收敛" },
  { id: "spectral.graph", label: "谱聚类相似图", prerequisite: "距离与相似性" },
  { id: "fcm.membership", label: "模糊隶属度", prerequisite: "K-Means 更新与收敛" },
] as const;

export default function LearnPage() {
  const router = useRouter();
  const [user, setUser] = useState<AccountProfile | null>(null);
  const [sessions, setSessions] = useState<LearningSessionSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [creating, setCreating] = useState(false);
  const createKey = useRef<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([me(), listSessions()])
      .then(([profile, recent]) => {
        if (!active) return;
        setUser(profile);
        setSessions(recent);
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
          <Link href="/settings/research">研究与隐私设置</Link>
          <button type="button" className={styles.textButton} onClick={signOut}>退出登录</button>
        </div>
      </header>
      {error && <p role="alert" className={styles.error}>{error}</p>}
      <section className={styles.hero}>
        <div>
          <h2>从一次可回放的实验开始</h2>
          <p>编辑二维数据，逐步观察 K-Means 的分配、更新和收敛。</p>
        </div>
        <button type="button" className={styles.primary} disabled={creating} onClick={startSession}>
          {creating ? "正在创建…" : "开始新实验"}
        </button>
      </section>
      <section className={styles.section}>
        <div className={styles.sectionTitle}><h2>最近的学习</h2><span>{sessions.length} 条</span></div>
        {sessions.length === 0 ? <p className={styles.empty}>还没有历史记录。开始实验后，你可以从这里继续。</p> : (
          <ul className={styles.sessionList}>
            {sessions.map((session) => (
              <li key={session.id}>
                <div>
                  <strong>{nodes.find((node) => node.id === session.knowledgeNodeId)?.label ?? session.knowledgeNodeId}</strong>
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
        <p className={styles.muted}>尚未进行无辅助测评，所有知识点目前均为“尚未评估”。</p>
        <ol className={styles.nodeGrid}>
          {nodes.map((node) => (
            <li key={node.id}>
              <strong>{node.label}</strong>
              <span>先修：{node.prerequisite}</span>
              <em>尚未评估</em>
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
