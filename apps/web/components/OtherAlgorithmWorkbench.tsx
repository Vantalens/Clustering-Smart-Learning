"use client";

import { useEffect, useRef, useState } from "react";
import {
  isDBSCANFramePayload,
  isAgglomerativeFramePayload,
  isGMMFramePayload,
  isSpectralFramePayload,
  isFuzzyCMeansFramePayload,
  isUuid,
  type ExperimentFrame,
  type ExperimentSnapshotExport,
  type JsonObject,
  type Point2D,
} from "@clustering/contracts";

import { getSession, me } from "@/lib/account";
import { LearningEventQueue } from "@/lib/eventSync";
import {
  draftFromOtherAlgorithmSnapshot,
  isOtherAlgorithmConfiguration,
  parseOtherAlgorithmDraft,
} from "@/lib/labRecovery";
import type { TutorFrameContext } from "@/lib/tutor";
import { SelectField } from "./SelectField";
import {
  ExperimentApiError,
  getAnyAlgorithmExperiment,
  initializeAlgorithm,
  resetAlgorithm,
  runAlgorithm,
  stepAlgorithm,
  type InitializeAlgorithmInput,
  type OtherAlgorithmConfiguration,
  type OtherAlgorithmId,
} from "@/lib/experiments";
import styles from "./otherAlgorithm.module.css";

const startingPoints: Point2D[] = [
  { id: "p1", x: 17, y: 20 }, { id: "p2", x: 22, y: 25 },
  { id: "p3", x: 26, y: 17 }, { id: "p4", x: 71, y: 70 },
  { id: "p5", x: 77, y: 75 }, { id: "p6", x: 82, y: 68 },
];

const colors = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#d97706", "#0891b2"];

function initialConfiguration(algorithm: OtherAlgorithmId): OtherAlgorithmConfiguration {
  switch (algorithm) {
    case "dbscan": return { eps: 12, minSamples: 3 };
    case "agglomerative": return { k: 2, linkage: "average" };
    case "gmm": return { k: 2, maxIterations: 100, tolerance: 1e-5, regularization: 1e-4 };
    case "spectral": return { k: 2, nNeighbors: 2, sigma: 15, maxIterations: 100 };
    case "fuzzy_cmeans": return { k: 2, fuzzifier: 2, maxIterations: 100, tolerance: 1e-5 };
  }
}

interface VisualState {
  pointColors: Map<string, string>;
  centers: { id: string; x: number; y: number; color: string }[];
  edges: { left: string; right: string; weight: number }[];
  activePointId: string | null;
  neighborIds: Set<string>;
}

function clusterColor(id: string | null, fallback = "#708396"): string {
  if (!id) return fallback;
  const number = Number(id.replace(/\D/g, ""));
  return Number.isInteger(number) && number > 0 ? colors[(number - 1) % colors.length] : fallback;
}

function visualState(frame: ExperimentFrame | undefined, points: Point2D[]): VisualState {
  const state: VisualState = {
    pointColors: new Map(), centers: [], edges: [], activePointId: null, neighborIds: new Set(),
  };
  if (!frame) return state;
  const payload = frame.payload;
  if (frame.algorithm === "dbscan" && isDBSCANFramePayload(payload)) {
    state.activePointId = payload.activePointId;
    state.neighborIds = new Set(payload.neighborIds);
    for (const point of payload.points) {
      state.pointColors.set(point.id, clusterColor(point.clusterId, point.status === "noise" ? "#87909a" : "#708396"));
    }
  } else if (frame.algorithm === "agglomerative" && isAgglomerativeFramePayload(payload)) {
    const clusters = payload.phase === "complete" ? payload.cutClusters : payload.clusters;
    const positions = new Map(points.map((point) => [point.id, point]));
    clusters.forEach((cluster, index) => {
      const color = colors[index % colors.length];
      const members = cluster.memberIds.map((id) => positions.get(id)).filter((point): point is Point2D => !!point);
      members.forEach((point) => state.pointColors.set(point.id, color));
      if (members.length > 1) {
        const x = members.reduce((sum, point) => sum + point.x, 0) / members.length;
        const y = members.reduce((sum, point) => sum + point.y, 0) / members.length;
        state.centers.push({ id: cluster.id, x, y, color });
        members.forEach((point) => state.edges.push({ left: cluster.id, right: point.id, weight: 0.5 }));
      }
    });
  } else if (frame.algorithm === "gmm" && isGMMFramePayload(payload)) {
    state.centers = payload.components.map((part, index) => ({
      id: part.id, x: part.mean[0], y: part.mean[1], color: colors[index % colors.length],
    }));
    payload.responsibilities?.forEach((row) => {
      const index = row.values.indexOf(Math.max(...row.values));
      state.pointColors.set(row.pointId, colors[index % colors.length]);
    });
  } else if (frame.algorithm === "spectral" && isSpectralFramePayload(payload)) {
    payload.edges?.forEach((edge) => state.edges.push({ left: edge.leftPointId, right: edge.rightPointId, weight: edge.weight }));
    payload.labels?.forEach((label) => state.pointColors.set(label.pointId, clusterColor(label.clusterId)));
  } else if (frame.algorithm === "fuzzy_cmeans" && isFuzzyCMeansFramePayload(payload)) {
    state.centers = payload.centers?.map((center, index) => ({
      ...center, color: colors[index % colors.length],
    })) ?? [];
    payload.memberships?.forEach((row) => {
      const index = row.values.indexOf(Math.max(...row.values));
      state.pointColors.set(row.pointId, colors[index % colors.length]);
    });
  }
  return state;
}

function evidence(frame: ExperimentFrame | undefined): React.ReactNode {
  if (!frame) return <p>初始化后可查看当前阶段证据。</p>;
  const payload = frame.payload;
  if (frame.algorithm === "dbscan" && isDBSCANFramePayload(payload)) {
    return <>
      <p>当前点：{payload.activePointId ?? "无"}；邻居：{payload.neighborIds.join("、") || "无"}；当前簇数：{payload.clusterCount}</p>
      <div className={styles.tableWrap}><table><thead><tr><th>点</th><th>状态</th><th>簇</th></tr></thead><tbody>
        {payload.points.map((point) => <tr key={point.id}><td>{point.id}</td><td>{point.status}</td><td>{point.clusterId ?? "未分配"}</td></tr>)}
      </tbody></table></div>
    </>;
  }
  if (frame.algorithm === "agglomerative" && isAgglomerativeFramePayload(payload)) {
    return <>
      {payload.phase === "merge" && <p>合并 {payload.leftClusterId} 与 {payload.rightClusterId}；合并距离：{payload.mergeDistance?.toFixed(3)}</p>}
      {payload.phase === "complete" && <p>完整合并树已构建；当前按 K={payload.cutK} 切割。</p>}
      <ol className={styles.clusterList}>{(payload.phase === "complete" ? payload.cutClusters : payload.clusters).map((cluster) =>
        <li key={cluster.id}><strong>{cluster.id}</strong>：{cluster.memberIds.join("、")}</li>)}</ol>
    </>;
  }
  if (frame.algorithm === "gmm" && isGMMFramePayload(payload)) {
    return <>
      <p>迭代 {payload.iteration}；对数似然：{payload.logLikelihood?.toFixed(3) ?? "本阶段未计算"}。责任度表示概率归属。</p>
      <div className={styles.tableWrap}><table><thead><tr><th>分量</th><th>均值</th><th>权重</th></tr></thead><tbody>
        {payload.components.map((part) => <tr key={part.id}><td>{part.id}</td><td>{part.mean.map((value) => value.toFixed(2)).join("、")}</td><td>{part.weight.toFixed(3)}</td></tr>)}
      </tbody></table></div>
      {payload.responsibilities && <p>示例责任度：{payload.responsibilities[0]?.pointId} → {payload.responsibilities[0]?.values.map((value) => value.toFixed(3)).join("、")}</p>}
    </>;
  }
  if (frame.algorithm === "spectral" && isSpectralFramePayload(payload)) {
    return <>
      {payload.phase === "similarity_graph" && <p>对称 K 近邻 RBF 相似图，共 {payload.edges?.length ?? 0} 条边；边权与原始距离分开记录。</p>}
      {payload.phase === "laplacian" && <p>对称归一化拉普拉斯；前几个特征值：{payload.eigenvalues?.slice(0, 4).map((value) => value.toFixed(3)).join("、")}</p>}
      {payload.phase === "embedding" && <p>谱嵌入已生成 {payload.vectors?.length ?? 0} 个向量，下一阶段在嵌入空间划分。</p>}
      {(payload.phase === "partition" || payload.phase === "complete") && <p>嵌入空间划分：{payload.labels?.map((label) => `${label.pointId}→${label.clusterId}`).join("；")}</p>}
      {payload.phase === "initialized" && <p>样本顺序按点 ID 固定。</p>}
    </>;
  }
  if (frame.algorithm === "fuzzy_cmeans" && isFuzzyCMeansFramePayload(payload)) {
    return <>
      <p>迭代 {payload.iteration}；模糊目标函数：{payload.objective?.toFixed(3) ?? "本阶段未计算"}。隶属度不是硬标签。</p>
      {payload.memberships && <div className={styles.tableWrap}><table><thead><tr><th>点</th><th>各簇隶属度</th></tr></thead><tbody>
        {payload.memberships.map((row) => <tr key={row.pointId}><td>{row.pointId}</td><td>{row.values.map((value) => value.toFixed(3)).join(" / ")}</td></tr>)}
      </tbody></table></div>}
    </>;
  }
  return <p>当前帧未通过专用契约校验。</p>;
}

export function OtherAlgorithmWorkbench({
  sessionId, algorithm, onActivityChange, onTutorFrameChange,
}: {
  sessionId: string;
  algorithm: OtherAlgorithmId;
  onActivityChange: (blocked: boolean) => void;
  onTutorFrameChange: (context: TutorFrameContext | null) => void;
}) {
  const [points, setPoints] = useState<Point2D[]>(startingPoints);
  const [configuration, setConfiguration] = useState<OtherAlgorithmConfiguration>(() => initialConfiguration(algorithm));
  const [seed, setSeed] = useState(7);
  const [snapshot, setSnapshot] = useState<ExperimentSnapshotExport | null>(null);
  const [conflict, setConflict] = useState<ExperimentSnapshotExport | null>(null);
  const [frameIndex, setFrameIndex] = useState(0);
  const [draftMode, setDraftMode] = useState(true);
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [preservedDraft, setPreservedDraft] = useState(false);
  const [playing, setPlaying] = useState(false);
  const playbackActive = playing && !draftMode && !!snapshot && frameIndex < snapshot.frames.length - 1;
  useEffect(() => {
    onActivityChange(playbackActive || busy);
    return () => onActivityChange(false);
  }, [playbackActive, busy, onActivityChange]);
  const [error, setError] = useState("");
  const [pendingEvents, setPendingEvents] = useState(0);
  const [syncError, setSyncError] = useState("");
  const demoSession = useRef<string | null>(null);
  const eventQueue = useRef<LearningEventQueue | null>(null);
  const lastParameterEvent = useRef<Record<string, number | string>>({});
  const pendingInit = useRef<{ signature: string; key: string; input: InitializeAlgorithmInput } | null>(null);
  const hasLocalDraft = useRef(false);
  const draftKey = `algorithm-draft:v1:${algorithm}:${sessionId}`;
  useEffect(() => { lastParameterEvent.current = {}; }, [snapshot?.experimentId]);

  useEffect(() => {
    let active = true;
    let stopSync: (() => void) | null = null;
    void (async () => {
      try {
        let latestId: string | null = null;
        if (isUuid(sessionId)) {
          const [profile, detail] = await Promise.all([me(), getSession(sessionId)]);
          if (!active) return;
          latestId = detail.latestExperimentId;
          try {
            const queue = new LearningEventQueue(profile.id, sessionId, window.localStorage);
            queue.setServerNextSequence(detail.nextEventSequence);
            eventQueue.current = queue;
            setPendingEvents(queue.pendingCount);
            stopSync = queue.start((pending, failure) => {
              if (!active) return;
              setPendingEvents(pending);
              setSyncError(failure ?? "");
            });
          } catch (failure) {
            setSyncError(failure instanceof Error ? failure.message : "事件队列恢复失败。");
          }
        } else {
          demoSession.current = crypto.randomUUID();
          latestId = window.localStorage.getItem(`algorithm-experiment:${algorithm}:${sessionId}`);
        }
        if (!active) return;
        let hadSavedDraft = false;
        try {
          const draft = parseOtherAlgorithmDraft(window.localStorage.getItem(draftKey), algorithm);
          if (draft) {
            setPoints(draft.points);
            setSeed(draft.seed);
            setConfiguration(draft.configuration);
            hadSavedDraft = true;
            hasLocalDraft.current = true;
            setPreservedDraft(true);
          }
        } catch { /* Malformed local data remains untouched; server history still loads. */ }
        if (latestId) {
          const latest = await getAnyAlgorithmExperiment(latestId);
          if (active) {
            if (!hadSavedDraft) {
              const draft = draftFromOtherAlgorithmSnapshot(latest, algorithm);
              if (draft) {
                setPoints(draft.points);
                setSeed(draft.seed);
                setConfiguration(draft.configuration);
              }
            }
            if (latest.algorithm === algorithm) {
              setSnapshot(latest);
              setFrameIndex(latest.frames.length - 1);
              setDraftMode(false);
            }
          }
        }
        if (active) setReady(true);
      } catch (failure) {
        if (active) setError(failure instanceof Error ? failure.message : "实验恢复失败。");
      }
    })();
    return () => { active = false; stopSync?.(); eventQueue.current = null; };
  }, [sessionId, algorithm, draftKey]);

  useEffect(() => {
    if (!ready || !draftMode) return;
    try { window.localStorage.setItem(draftKey, JSON.stringify({ points, configuration, seed })); }
    catch { /* Active in-memory draft remains available. */ }
  }, [ready, draftMode, draftKey, points, configuration, seed]);

  useEffect(() => {
    if (!playbackActive || !snapshot) return;
    const nextIndex = frameIndex + 1;
    const timer = window.setTimeout(() => {
      setFrameIndex(nextIndex);
      if (nextIndex >= snapshot.frames.length - 1) setPlaying(false);
    }, 550);
    return () => window.clearTimeout(timer);
  }, [playbackActive, snapshot, frameIndex]);

  function updateNumber(field: string, value: number) {
    setConfiguration((current) => ({ ...current, [field]: value }) as OtherAlgorithmConfiguration);
  }

  function recordSemanticEvent(eventType: string, payload: JsonObject, focusedPanel: string) {
    const queue = eventQueue.current;
    if (!queue || !snapshot) return;
    try {
      queue.enqueue({
        eventType, target: snapshot.experimentId, payload, experimentVersion: snapshot.version,
        viewState: {
          route: `/lab/${sessionId}`, visible: !document.hidden, focusedPanel,
          selectedObjectIds: [], animationState: playbackActive ? "playing" : "idle", typing: false,
        },
        source: "student",
      });
      setPendingEvents(queue.pendingCount);
    } catch (failure) {
      setSyncError(failure instanceof Error ? failure.message : "事件记录失败。");
    }
  }

  function recordParameter(name: string, value: number | string) {
    if (!snapshot || (typeof value === "number" && !Number.isFinite(value))) return;
    const baseline = lastParameterEvent.current[name] ??
      (name === "seed" ? snapshot.randomSeed : (snapshot.configuration as unknown as Record<string, number | string>)[name]);
    if (value === baseline) return;
    lastParameterEvent.current[name] = value;
    recordSemanticEvent("parameter.changed", { name, value }, "controls");
  }

  function numeric(label: string, field: string, min: number, step = 1) {
    const value = (displayedConfiguration as unknown as Record<string, number>)[field];
    return <label key={field}>{label}<input type="number" min={min} step={step} value={value}
      disabled={!draftMode || busy} onChange={(event) => updateNumber(field, Number(event.target.value))}
      onBlur={() => recordParameter(field, value)} /></label>;
  }

  function handleError(failure: unknown) {
    setError(failure instanceof Error ? failure.message : "算法实验失败，请重试。");
    setPlaying(false);
    if (failure instanceof ExperimentApiError && failure.status === 409 && snapshot) {
      void getAnyAlgorithmExperiment(snapshot.experimentId)
        .then((latest) => { if (latest.algorithm === algorithm) setConflict(latest); })
        .catch(() => undefined);
    }
  }

  function recordEvent(action: "initialized" | "step" | "run" | "reset", experimentId: string, version: number, frameCount: number) {
    const queue = eventQueue.current;
    if (!queue) return;
    try {
      queue.enqueue({
        eventType: `experiment.${action}`,
        target: experimentId,
        payload: { algorithm, frameCount },
        experimentVersion: version,
        viewState: {
          route: `/lab/${sessionId}`, visible: !document.hidden, focusedPanel: "algorithm",
          selectedObjectIds: [], animationState: playing ? "playing" : "idle", typing: false,
        },
        source: "student",
      });
      setPendingEvents(queue.pendingCount);
    } catch (failure) {
      setSyncError(failure instanceof Error ? failure.message : "事件记录失败。");
    }
  }

  async function initialize() {
    if (!ready || busy) return;
    setBusy(true); setError(""); setConflict(null);
    try {
      if (!Number.isInteger(seed) || seed < 0 || seed > 0xffffffff) throw new Error("随机种子必须为 0 到 4294967295 的整数。");
      const actualSession = isUuid(sessionId) ? sessionId : demoSession.current ?? crypto.randomUUID();
      demoSession.current = actualSession;
      const signature = JSON.stringify({ actualSession, points, configuration, seed, algorithm });
      if (!pendingInit.current || pendingInit.current.signature !== signature) {
        pendingInit.current = {
          signature,
          key: crypto.randomUUID(),
          input: {
            sessionId: actualSession,
            dataset: { datasetVersion: crypto.randomUUID(), points },
            preprocessVersion: "none-v1", randomSeed: seed, algorithm, configuration,
          },
        };
      }
      const created = await initializeAlgorithm(pendingInit.current.input, pendingInit.current.key);
      pendingInit.current = null;
      hasLocalDraft.current = false;
      setPreservedDraft(false);
      try { window.localStorage.removeItem(draftKey); }
      catch { /* A submitted draft no longer has priority even if cleanup is unavailable. */ }
      setSnapshot(created); setFrameIndex(0); setDraftMode(false);
      recordEvent("initialized", created.experimentId, created.version, created.frames.length);
      if (!isUuid(sessionId)) {
        try { window.localStorage.setItem(`algorithm-experiment:${algorithm}:${sessionId}`, created.experimentId); }
        catch { /* Demo session still works in this tab. */ }
      }
    } catch (failure) {
      if (!(failure instanceof ExperimentApiError && failure.code === "NETWORK_ERROR")) pendingInit.current = null;
      handleError(failure);
    } finally { setBusy(false); }
  }

  async function command(action: "step" | "run" | "reset") {
    if (!snapshot || busy) return;
    setBusy(true); setError(""); setConflict(null); setPlaying(false);
    try {
      const result = action === "step"
        ? await stepAlgorithm(snapshot.experimentId, snapshot.version, algorithm)
        : action === "run"
          ? await runAlgorithm(snapshot.experimentId, snapshot.version, algorithm)
          : await resetAlgorithm(snapshot.experimentId, snapshot.version, algorithm);
      const frames = "frame" in result ? [result.frame] : result.frames;
      if (result.version !== snapshot.version + 1 || frames.some((frame) =>
        frame.experimentId !== snapshot.experimentId || frame.experimentVersion !== result.version)) {
        throw new ExperimentApiError(0, "INVALID_RESPONSE", "实验版本或帧不一致。");
      }
      setSnapshot({ ...snapshot, version: result.version, frames: [...snapshot.frames, ...frames] });
      recordEvent(action, snapshot.experimentId, result.version, frames.length);
      setFrameIndex(snapshot.frames.length);
      setPlaying(action === "run" && frames.length > 1);
    } catch (failure) { handleError(failure); }
    finally { setBusy(false); }
  }

  function editDraft() {
    if (!hasLocalDraft.current && snapshot) {
      const draft = draftFromOtherAlgorithmSnapshot(snapshot, algorithm);
      if (draft) {
        setPoints(draft.points);
        setSeed(draft.seed);
        setConfiguration(draft.configuration);
      }
    }
    hasLocalDraft.current = true;
    setPreservedDraft(true);
    setDraftMode(true);
    setPlaying(false);
  }

  const frame = draftMode ? undefined : snapshot?.frames[frameIndex];
  useEffect(() => {
    if (!frame) {
      onTutorFrameChange(null);
      return;
    }
    onTutorFrameChange({
      experimentId: frame.experimentId,
      experimentVersion: frame.experimentVersion,
      frameId: frame.frameId,
    });
    return () => onTutorFrameChange(null);
  }, [frame, onTutorFrameChange]);
  const phase = frame?.payload.phase as string | undefined;
  const currentPoints = draftMode ? points : snapshot?.dataset.points ?? points;
  const visual = visualState(frame, currentPoints);
  const terminal = frame?.terminal ?? false;
  const hasHistory = !!snapshot && !draftMode;
  const historyConfiguration = snapshot && isOtherAlgorithmConfiguration(algorithm, snapshot.configuration)
    ? snapshot.configuration : null;
  const displayedConfiguration = draftMode || !historyConfiguration ? configuration : historyConfiguration;
  const displayedSeed = draftMode || !snapshot ? seed : snapshot.randomSeed;
  const numericConfig = displayedConfiguration as unknown as Record<string, number>;

  return <div className={styles.layout}>
    <aside className={styles.panel}>
      <p className={styles.eyebrow}>算法配置</p>
      <h2>数据与参数</h2>
      <p className={styles.muted}>同一数据可用于不同算法实验。参数只影响当前新实验。</p>
      <label>随机种子<input type="number" min={0} max={0xffffffff} value={displayedSeed}
        disabled={!draftMode || busy} onChange={(event) => setSeed(Number(event.target.value))}
        onBlur={() => recordParameter("seed", seed)} /></label>
      {algorithm === "dbscan" && <>{numeric("邻域半径 eps", "eps", 0.001, 0.1)}{numeric("最少样本数", "minSamples", 1)}</>}
      {algorithm === "agglomerative" && <>{numeric("切割簇数 K", "k", 1)}<label>连接准则<SelectField
        value={(displayedConfiguration as { linkage: string }).linkage} disabled={!draftMode || busy}
        onChange={(next) => {
          setConfiguration({ ...configuration, linkage: next } as OtherAlgorithmConfiguration);
          recordParameter("linkage", next);
        }}>
        <option value="single">单连接</option><option value="complete">全连接</option><option value="average">平均连接</option>
      </SelectField></label></>}
      {algorithm === "gmm" && <>{numeric("分量数 K", "k", 1)}{numeric("最大迭代", "maxIterations", 1)}{numeric("容差", "tolerance", 0, 0.00001)}{numeric("协方差正则", "regularization", 0.000000000001, 0.0001)}</>}
      {algorithm === "spectral" && <>{numeric("簇数 K", "k", 1)}{numeric("邻居数", "nNeighbors", 1)}{numeric("RBF σ", "sigma", 0.001, 0.1)}{numeric("划分最大迭代", "maxIterations", 1)}</>}
      {algorithm === "fuzzy_cmeans" && <>{numeric("簇数 K", "k", 1)}{numeric("模糊系数 m", "fuzzifier", 1.01, 0.1)}{numeric("最大迭代", "maxIterations", 1)}{numeric("容差", "tolerance", 0, 0.00001)}</>}
      {draftMode && <>
        <h3>二维点集</h3>
        <div className={styles.pointEditor}>{points.map((point) => <div key={point.id} className={styles.pointRow}>
          <strong>{point.id}</strong>
          <input aria-label={`${point.id} X`} type="number" min={0} max={100} value={point.x}
            onChange={(event) => setPoints((current) => current.map((item) => item.id === point.id ? { ...item, x: Math.max(0, Math.min(100, Number(event.target.value))) } : item))} />
          <input aria-label={`${point.id} Y`} type="number" min={0} max={100} value={point.y}
            onChange={(event) => setPoints((current) => current.map((item) => item.id === point.id ? { ...item, y: Math.max(0, Math.min(100, Number(event.target.value))) } : item))} />
          <button type="button" disabled={points.length <= (algorithm === "spectral" ? 2 : 1)}
            onClick={() => setPoints((current) => current.filter((item) => item.id !== point.id))}>删除</button>
        </div>)}</div>
        <button type="button" disabled={points.length >= 500} onClick={() => {
          let next = 1; const ids = new Set(points.map((point) => point.id));
          while (ids.has(`p${next}`)) next += 1;
          setPoints([...points, { id: `p${next}`, x: 50, y: 50 }]);
        }}>添加点</button>
      </>}
      <div className={styles.actions}>
        <button type="button" disabled={!draftMode || !ready || busy} onClick={() => void initialize()}>初始化新实验</button>
        <button type="button" disabled={draftMode || busy} onClick={editDraft}>编辑新草稿</button>
      </div>
      {!draftMode && preservedDraft && <p className={styles.muted}>本机未提交草稿已保留；点击“编辑新草稿”可继续编辑。</p>}
      <p className={styles.muted}>当前 {currentPoints.length}/500 点。{numericConfig.k ? `目标簇数 ${numericConfig.k}。` : ""}</p>
    </aside>
    <section className={styles.panel}>
      <p className={styles.eyebrow}>{algorithm} · {algorithm === "dbscan" || algorithm === "agglomerative" ? "完整逐步" : "关键阶段"}</p>
      <h1>{phase ?? "等待初始化"}</h1>
      {!ready && !error && <p role="status">正在恢复学习会话…</p>}
      {error && <p role="alert" className={styles.error}>{error}</p>}
      {isUuid(sessionId) && ready && <p role="status">学习事件待同步：{pendingEvents} 条{syncError ? `；${syncError}` : ""}</p>}
      {conflict && <div className={styles.error}>实验版本已变化。
        <button type="button" onClick={() => { setSnapshot(conflict); setFrameIndex(conflict.frames.length - 1); setConflict(null); }}>载入最新状态</button>
        <button type="button" onClick={() => { setDraftMode(true); setConflict(null); }}>保留当前草稿</button>
      </div>}
      <svg className={styles.canvas} viewBox="0 0 100 100" role="img" aria-label="当前聚类点集">
        {visual.edges.map((edge, index) => {
          const left = currentPoints.find((point) => point.id === edge.left) ?? visual.centers.find((center) => center.id === edge.left);
          const right = currentPoints.find((point) => point.id === edge.right);
          return left && right ? <line key={`${edge.left}-${edge.right}-${index}`}
            x1={left.x} y1={left.y} x2={right.x} y2={right.y}
            stroke="#7e9fbb" strokeWidth={Math.max(0.12, edge.weight * 0.5)} /> : null;
        })}
        {currentPoints.map((point) => <circle key={point.id} cx={point.x} cy={point.y} r="2.2"
          fill={visual.pointColors.get(point.id) ?? "#708396"}
          stroke={visual.activePointId === point.id ? "#111827" : visual.neighborIds.has(point.id) ? "#e9a21b" : "white"}
          strokeWidth={visual.activePointId === point.id ? "1" : ".5"}>
          <title>{`${point.id} (${point.x}, ${point.y})`}</title>
        </circle>)}
        {visual.centers.map((center) => <g key={center.id} transform={`translate(${center.x} ${center.y})`}>
          <path d="M 0 -3 L 3 0 L 0 3 L -3 0 Z" fill={center.color} stroke="#183047" strokeWidth=".6" />
          <title>{center.id}</title>
        </g>)}
      </svg>
      <div className={styles.actions}>
        <button type="button" disabled={!hasHistory || terminal || busy} onClick={() => void command("step")}>单步</button>
        <button type="button" disabled={!hasHistory || terminal || busy} onClick={() => void command("run")}>连续运行</button>
        <button type="button" disabled={!hasHistory || busy} onClick={() => void command("reset")}>重置</button>
        <button type="button" disabled={!hasHistory || (snapshot?.frames.length ?? 0) < 2}
          onClick={() => { if (frameIndex >= (snapshot?.frames.length ?? 1) - 1) setFrameIndex(0); setPlaying(!playbackActive); }}>{playbackActive ? "暂停播放" : "播放"}</button>
        <button type="button" disabled={!hasHistory || frameIndex === 0} onClick={() => { setPlaying(false); setFrameIndex((index) => index - 1); }}>回退查看</button>
      </div>
      {hasHistory && <>
        <label>时间轴：{frameIndex + 1}/{snapshot.frames.length}
          <input type="range" min={0} max={snapshot.frames.length - 1} value={frameIndex}
            onChange={(event) => { setPlaying(false); setFrameIndex(Number(event.target.value)); }} />
        </label>
        <details className={styles.evidence} onToggle={(event) => {
          if (event.currentTarget.open) recordSemanticEvent("metric.viewed", { metric: "stage_evidence" }, "evidence");
        }}><summary>查看当前阶段证据</summary>{evidence(frame)}</details>
        {frame?.terminal && <p>终止原因：{String(frame.payload.terminationReason ?? "完成")}。</p>}
      </>}
    </section>
  </div>;
}
