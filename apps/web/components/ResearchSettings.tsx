"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { me } from "@/lib/account";
import { getResearchConsent, putResearchConsent, requestDataDeletion, type ResearchConsent } from "@/lib/research";
import styles from "./researchSettings.module.css";

export function ResearchSettings() {
  const [consent, setConsent] = useState<ResearchConsent | null>(null);
  const [ownerId, setOwnerId] = useState<string | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [deletionStatus, setDeletionStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const deletionKey = useRef<string | null>(null);

  useEffect(() => {
    let active = true;
    void Promise.all([me(), getResearchConsent()]).then(([account, current]) => {
      if (!active) return;
      setOwnerId(account.id);
      setConsent(current);
    }).catch((failure) => { if (active) setError(failure instanceof Error ? failure.message : "读取失败。"); });
    return () => { active = false; };
  }, []);

  async function change(status: "granted" | "withdrawn") {
    if (!consent || busy) return;
    setBusy(true);
    setError(null);
    try { setConsent(await putResearchConsent(status, consent.textVersion)); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "更新失败。"); }
    finally { setBusy(false); }
  }

  async function requestDeletion() {
    if (!confirmed || !ownerId || busy) return;
    setBusy(true);
    setError(null);
    if (!deletionKey.current) deletionKey.current = crypto.randomUUID();
    try {
      const result = await requestDataDeletion(deletionKey.current);
      setDeletionStatus(`已收到请求 ${result.requestId}，当前状态：待处理。`);
      setConfirmed(false);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "提交失败，请重试。"); }
    finally { setBusy(false); }
  }

  return <section className={styles.panel}>
    <p className={styles.eyebrow}>个人设置 · 隐私</p>
    <h1>研究授权与数据请求</h1>
    {!ownerId && <p><Link href="/login?returnTo=%2Fsettings%2Fresearch">登录后查看本人设置</Link></p>}
    {error && <p role="alert" className={styles.error}>{error}</p>}
    <div className={styles.card}>
      <h2>研究授权</h2>
      {!consent ? <p>正在读取当前状态…</p> : <>
        <p>当前状态：<strong>{consent.status === "granted" ? "已授权" :
          consent.status === "withdrawn" ? "已撤回" : "未授权"}</strong></p>
        {consent.effectiveAt && <p>最近变更：{new Date(consent.effectiveAt).toLocaleString("zh-CN")}</p>}
        <p>文字版本：{consent.textVersion}。研究授权默认关闭；课程使用不依赖研究授权。</p>
        {consent.enabled ? <p>当前仅供本地合成数据验证；正式研究文字及审批尚待确认。</p> :
          <p>当前未开放授予授权，待正式研究文字、保存期限与审批条件确认。</p>}
        <div className={styles.actions}>
          <button type="button" disabled={!consent.enabled || busy || consent.status === "granted"}
            onClick={() => void change("granted")}>授权研究使用</button>
          <button type="button" disabled={busy || consent.status !== "granted"}
            onClick={() => void change("withdrawn")}>撤回授权</button>
        </div>
      </>}
    </div>
    <div className={styles.card}>
      <h2>申请删除账号与学习数据</h2>
      <p>提交后只登记处理请求；数据不会在点击后立即删除，处理结果仍需人工核对。</p>
      <label className={styles.confirm}>
        <input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />
        我确认申请删除本人账号与学习数据，并了解当前只是登记请求。
      </label>
      <button type="button" disabled={!ownerId || !confirmed || busy} onClick={() => void requestDeletion()}>
        提交删除请求
      </button>
      {deletionStatus && <p role="status">{deletionStatus}</p>}
    </div>
  </section>;
}
