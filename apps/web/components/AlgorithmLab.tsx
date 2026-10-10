"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { AlgorithmId, TeachingAction } from "@clustering/contracts";

import { getAlgorithmCapabilities } from "@/lib/experiments";
import { KMeansWorkbench } from "./KMeansWorkbench";
import { OtherAlgorithmWorkbench } from "./OtherAlgorithmWorkbench";
import { SelectField } from "./SelectField";
import { TutorPanel } from "./TutorPanel";
import { actionMatchesContext, type TutorContext } from "@/lib/tutorContext";
import styles from "./algorithmLab.module.css";

const labels: Record<AlgorithmId, string> = {
  kmeans: "K-Means",
  dbscan: "DBSCAN",
  agglomerative: "凝聚式层次聚类",
  gmm: "高斯混合模型",
  spectral: "谱聚类",
  fuzzy_cmeans: "模糊 C-Means",
};

export function AlgorithmLab({ sessionId }: { sessionId: string }) {
  const [algorithm, setAlgorithm] = useState<AlgorithmId>("kmeans");
  const [available, setAvailable] = useState<AlgorithmId[]>(["kmeans"]);
  const [capabilityError, setCapabilityError] = useState("");
  const [activityBlocked, setActivityBlocked] = useState(false);
  const [context, setContext] = useState<TutorContext | null>(null);
  const contextRef = useRef<TutorContext | null>(null);
  const updateContext = useCallback((next: TutorContext | null) => {
    contextRef.current = next;
    setContext(next);
  }, []);
  const actionHandler = useRef<((action: TeachingAction) => void) | null>(null);
  const registerActionHandler = useCallback((handler: ((action: TeachingAction) => void) | null) => {
    actionHandler.current = handler;
  }, []);

  useEffect(() => {
    let active = true;
    void getAlgorithmCapabilities()
      .then((items) => {
        if (active) setAvailable(items.filter((item) => item.status === "available").map((item) => item.id));
      })
      .catch(() => { if (active) setCapabilityError("暂时无法读取算法能力，请稍后重试。"); });
    return () => { active = false; };
  }, []);

  return <>
    <nav className={styles.selector} aria-label="选择聚类算法">
      <label htmlFor="algorithm-select">实验算法</label>
      <SelectField id="algorithm-select" value={algorithm} className={styles.selectorField}
        onChange={(next) => { updateContext(null); setAlgorithm(next as AlgorithmId); }}>
        {available.map((id) => <option key={id} value={id}>{labels[id]}</option>)}
      </SelectField>
      <span>{algorithm === "kmeans" || algorithm === "dbscan" || algorithm === "agglomerative" ? "完整逐步" : "关键阶段"}</span>
    </nav>
    {capabilityError && <p role="alert" className={styles.error}>{capabilityError}</p>}
    <div className={styles.workspace}>
      <div className={styles.workbench}>{algorithm === "kmeans" ?
        <KMeansWorkbench sessionId={sessionId} registerActionHandler={registerActionHandler}
          onActivityChange={setActivityBlocked} onContextChange={updateContext} /> :
        <OtherAlgorithmWorkbench key={algorithm} sessionId={sessionId} algorithm={algorithm}
          onActivityChange={setActivityBlocked} onContextChange={updateContext} />}</div>
      <TutorPanel key={sessionId} sessionId={sessionId} context={context}
        activityBlocked={activityBlocked} onActionConfirmed={(action) => {
        if (!actionMatchesContext(action, contextRef.current)) {
          setCapabilityError("这条建议来自另一实验或帧，请在当前画布重新提问。");
          return;
        }
        if (actionHandler.current) actionHandler.current(action);
        else setCapabilityError("建议已确认。请切换到 K-Means 工作台并手动调整参数。");
      }} />
    </div>
  </>;
}
