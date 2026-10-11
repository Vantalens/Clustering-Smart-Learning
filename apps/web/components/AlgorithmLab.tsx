"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { isUuid, type AlgorithmId, type TeachingAction } from "@clustering/contracts";

import { getSession } from "@/lib/account";
import { getAlgorithmCapabilities, getAnyAlgorithmExperiment } from "@/lib/experiments";
import { restoredSessionAlgorithm } from "@/lib/labRecovery";
import { teachingActionMatchesFrame, type TutorFrameContext } from "@/lib/tutor";
import { KMeansWorkbench } from "./KMeansWorkbench";
import { OtherAlgorithmWorkbench } from "./OtherAlgorithmWorkbench";
import { SelectField } from "./SelectField";
import { TutorPanel } from "./TutorPanel";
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
  const [restoringAlgorithm, setRestoringAlgorithm] = useState(true);
  const [activityBlocked, setActivityBlocked] = useState(false);
  const [tutorFrame, setTutorFrame] = useState<TutorFrameContext | null>(null);
  const tutorFrameRef = useRef<TutorFrameContext | null>(null);
  const updateTutorFrame = useCallback((next: TutorFrameContext | null) => {
    tutorFrameRef.current = next;
    setTutorFrame(next);
  }, []);
  const actionHandler = useRef<((action: TeachingAction) => void) | null>(null);
  const userSelectedAlgorithm = useRef(false);
  const registerActionHandler = useCallback((handler: ((action: TeachingAction) => void) | null) => {
    actionHandler.current = handler;
  }, []);

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const items = await getAlgorithmCapabilities();
        if (!active) return;
        const availableAlgorithms = items.filter((item) => item.status === "available").map((item) => item.id);
        setAvailable(availableAlgorithms);
        if (isUuid(sessionId)) {
          const detail = await getSession(sessionId);
          if (!active || !detail.latestExperimentId) return;
          const latest = await getAnyAlgorithmExperiment(detail.latestExperimentId);
          if (!active || userSelectedAlgorithm.current) return;
          const restored = restoredSessionAlgorithm(latest, availableAlgorithms);
          if (restored) setAlgorithm(restored);
          else setCapabilityError("最近实验使用的算法当前不可用，已保留默认算法。");
        }
      } catch {
        if (active) setCapabilityError("暂时无法恢复算法能力与最近实验，请稍后重试。");
      } finally {
        if (active) setRestoringAlgorithm(false);
      }
    })();
    return () => { active = false; };
  }, [sessionId]);

  return <>
    <nav className={styles.selector} aria-label="选择聚类算法">
      <label htmlFor="algorithm-select">实验算法</label>
      <SelectField id="algorithm-select" value={algorithm} className={styles.selectorField}
        disabled={restoringAlgorithm}
        onChange={(next) => {
          userSelectedAlgorithm.current = true;
          updateTutorFrame(null);
          setAlgorithm(next as AlgorithmId);
        }}>
        {available.map((id) => <option key={id} value={id}>{labels[id]}</option>)}
      </SelectField>
      <span>{algorithm === "kmeans" || algorithm === "dbscan" || algorithm === "agglomerative" ? "完整逐步" : "关键阶段"}</span>
    </nav>
    {restoringAlgorithm && <p role="status">正在恢复最近实验算法…</p>}
    {capabilityError && <p role="alert" className={styles.error}>{capabilityError}</p>}
    {!restoringAlgorithm && <div className={styles.workspace}>
      <div className={styles.workbench}>{algorithm === "kmeans" ?
        <KMeansWorkbench sessionId={sessionId} registerActionHandler={registerActionHandler}
          onActivityChange={setActivityBlocked} onTutorFrameChange={updateTutorFrame} /> :
        <OtherAlgorithmWorkbench key={algorithm} sessionId={sessionId} algorithm={algorithm}
          onActivityChange={setActivityBlocked} onTutorFrameChange={updateTutorFrame} />}</div>
      <TutorPanel key={sessionId} sessionId={sessionId} activityBlocked={activityBlocked}
        frameContext={tutorFrame} onActionConfirmed={(action) => {
        if (!teachingActionMatchesFrame(action, tutorFrameRef.current)) {
          setCapabilityError("这条建议来自另一实验或帧，请在当前画布重新提问。");
          return;
        }
        if (actionHandler.current) actionHandler.current(action);
        else setCapabilityError("建议已确认。请切换到 K-Means 工作台并手动调整参数。");
      }} />
    </div>}
  </>;
}
