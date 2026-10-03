"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { ApiError, getReplay, getSession, type LearningSessionDetail, type ReplayItem } from "@/lib/account";
import styles from "./history.module.css";

const operationLabels: Record<string, string> = {
  initialize: "初始化实验",
  step: "单步运行",
  run: "连续运行",
  reset: "重置实验",
};

export function HistoryView({ sessionId }: { sessionId: string }) {
  const [session, setSession] = useState<LearningSessionDetail | null>(null);
  const [items, setItems] = useState<ReplayItem[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([getSession(sessionId), getReplay(sessionId)])
      .then(([detail, page]) => {
        if (!active) return;
        setSession(detail);
        setItems(page.items);
        setNextCursor(page.nextCursor);
      })
      .catch((failure) => {
        if (active) setError(failure instanceof ApiError ? failure.message : "回放加载失败，请重试。");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [sessionId]);

  const loadMore = async () => {
    if (!nextCursor || loadingMore) return;
    setLoadingMore(true);
    setError("");
    try {
      const page = await getReplay(sessionId, nextCursor);
      setItems((current) => [...current, ...page.items]);
      setNextCursor(page.nextCursor);
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "更多记录加载失败，请重试。");
    } finally {
      setLoadingMore(false);
    }
  };

  return (
    <main className={styles.shell}>
      <Link className={styles.back} href="/learn">← 返回学习空间</Link>
      <p className={styles.eyebrow}>学习历史</p>
      <h1>会话回放</h1>
      {loading && <p role="status">正在读取已确认记录…</p>}
      {error && <p role="alert" className={styles.error}>{error}</p>}
      {session && (
        <>
          <section className={styles.summary}>
            <div>
              <strong>{session.knowledgeNodeId}</strong>
              <p>状态：{session.status === "completed" ? "已完成" : "可继续"}</p>
              <p>最近实验版本：{session.latestExperimentVersion ?? "尚无实验"}</p>
            </div>
            <Link className={styles.button} href={`/lab/${session.id}`}>继续实验</Link>
          </section>
          <section>
            <h2>已确认时间线</h2>
            {items.length === 0 ? <p className={styles.empty}>这次会话还没有实验命令或语义事件。</p> : (
              <ol className={styles.timeline}>
                {items.map((item, index) => (
                  <li key={`${item.kind}-${item.eventId ?? item.experimentId}-${item.version ?? item.sequence}-${index}`}>
                    <span className={styles.time}>{new Date(item.at).toLocaleString("zh-CN")}</span>
                    <div>
                      <strong>{item.kind === "experiment" ? operationLabels[item.operation ?? ""] ?? "实验操作" : "语义事件"}</strong>
                      <p>{item.kind === "experiment" ? `实验版本 ${item.version}` : `事件序号 ${item.sequence}`}</p>
                    </div>
                  </li>
                ))}
              </ol>
            )}
            {nextCursor && <button className={styles.button} disabled={loadingMore} onClick={() => void loadMore()}>
              {loadingMore ? "正在加载…" : "加载更多记录"}
            </button>}
          </section>
        </>
      )}
    </main>
  );
}
