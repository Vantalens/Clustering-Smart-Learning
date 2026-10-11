"use client";

import { useEffect, useRef, useState, type PointerEvent } from "react";
import {
  isExperimentDataset,
  isKMeansFramePayload,
  isKMeansConfiguration,
  isUuid,
  type ExperimentFrame,
  type ExperimentSnapshotExport,
  type KMeansConfiguration,
  type KMeansFramePayload,
  type JsonObject,
  type Point2D,
  type TeachingAction,
} from "@clustering/contracts";
import { getSession, me } from "@/lib/account";
import { LearningEventQueue } from "@/lib/eventSync";
import type { TutorFrameContext } from "@/lib/tutor";
import { SelectField } from "./SelectField";

import {
  ExperimentApiError,
  getAnyAlgorithmExperiment,
  getExperiment,
  initializeExperiment,
  resetExperiment,
  runExperiment,
  stepExperiment,
  type InitializeExperimentInput,
} from "@/lib/experiments";

const initialPoints: Point2D[] = [
  { id: "p1", x: 16, y: 23 }, { id: "p2", x: 22, y: 28 },
  { id: "p3", x: 27, y: 17 }, { id: "p4", x: 18, y: 35 },
  { id: "p5", x: 70, y: 69 }, { id: "p6", x: 77, y: 75 },
  { id: "p7", x: 83, y: 64 }, { id: "p8", x: 69, y: 81 },
];

const clusterColors = [
  "#2563eb", "#dc2626", "#16a34a", "#9333ea", "#d97706",
  "#0891b2", "#be185d", "#4d7c0f", "#7c3aed", "#334155",
];

type DragTarget = { kind: "point" | "center"; id: string };
type Mode = "draft" | "history";

function defaultCenters(k: number): Point2D[] {
  return Array.from({ length: k }, (_, index) => ({
    id: `c${index + 1}`,
    x: Math.min(85, 20 + (index % 5) * 16),
    y: index < 5 ? 25 : 75,
  }));
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "实验操作失败，请重试。";
}

function phaseLabel(phase: string): string {
  const labels: Record<string, string> = {
    idle: "待初始化", initialized: "中心已初始化", assign: "样本分配",
    update: "中心更新", converged: "运行结束",
  };
  return labels[phase] ?? phase;
}

function boundedCoordinate(value: number): number {
  return Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0;
}

export function KMeansWorkbench({
  sessionId, registerActionHandler, onActivityChange, onTutorFrameChange,
}: {
  sessionId: string;
  registerActionHandler: (handler: ((action: TeachingAction) => void) | null) => void;
  onActivityChange: (blocked: boolean) => void;
  onTutorFrameChange: (context: TutorFrameContext | null) => void;
}) {
  const [points, setPoints] = useState<Point2D[]>(initialPoints);
  const [k, setK] = useState(2);
  const [seed, setSeed] = useState(7);
  const [initialization, setInitialization] = useState<KMeansConfiguration["initialization"]>("kmeans++");
  const [manualCenters, setManualCenters] = useState<Point2D[]>(defaultCenters(2));
  const [snapshot, setSnapshot] = useState<ExperimentSnapshotExport | null>(null);
  const [conflict, setConflict] = useState<ExperimentSnapshotExport | null>(null);
  const [mode, setMode] = useState<Mode>("draft");
  const [frameIndex, setFrameIndex] = useState(0);
  const [selectedPointId, setSelectedPointId] = useState<string | null>(null);
  const [newPointX, setNewPointX] = useState(50);
  const [newPointY, setNewPointY] = useState(50);
  const [drag, setDrag] = useState<DragTarget | null>(null);
  const [busy, setBusy] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ownerId, setOwnerId] = useState<string | null>(null);
  const [restoring, setRestoring] = useState(true);
  const [pendingEvents, setPendingEvents] = useState(0);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [suggestionNote, setSuggestionNote] = useState<string | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const demoSessionId = useRef<string | null>(null);
  const restoredDraft = useRef(false);
  const eventQueue = useRef<LearningEventQueue | null>(null);
  const lastParameterEvent = useRef<Record<string, string | number>>({});
  const restoreVersion = useRef(0);
  const pendingInitialization = useRef<{
    signature: string;
    input: InitializeExperimentInput;
    key: string;
  } | null>(null);
  useEffect(() => { lastParameterEvent.current = {}; }, [snapshot?.experimentId]);
  useEffect(() => {
    registerActionHandler((action) => {
      const payload = action.action;
      const visibleFrame = mode === "history" ? snapshot?.frames[frameIndex] : undefined;
      const matchesVisibleFrame = !!snapshot && !!visibleFrame &&
        action.experimentId === snapshot.experimentId &&
        action.experimentVersion === visibleFrame.experimentVersion &&
        action.frameId === visibleFrame.frameId;
      if (payload.type === "highlight_points") {
        if (!matchesVisibleFrame || mode !== "history" ||
            payload.pointIds.length !== 1 ||
            !snapshot?.dataset.points.some((point) => point.id === payload.pointIds[0])) {
          setSuggestionNote("高亮目标不属于当前实验快照，请刷新后重新提问。");
          return;
        }
        setSelectedPointId(payload.pointIds[0]);
        setSuggestionNote(`已在画布标示点 ${payload.pointIds[0]}。`);
        return;
      }
      if (payload.type !== "suggest_parameter" || payload.name !== "k" ||
          !Number.isInteger(payload.value) || typeof payload.value !== "number" || !snapshot) return;
      if (!matchesVisibleFrame ||
          payload.value < 1 || payload.value > Math.min(10, snapshot.dataset.points.length)) {
        setSuggestionNote("建议对应的实验版本已变化，请刷新后重新提问。");
        return;
      }
      setPoints(snapshot.dataset.points.map((point) => ({ ...point })));
      setK(payload.value);
      setManualCenters(defaultCenters(payload.value));
      setMode("draft");
      setPlaying(false);
      restoredDraft.current = true;
      setSuggestionNote(`已把 k=${payload.value} 放入新实验草稿；确认数据和参数后再初始化。`);
    });
    return () => registerActionHandler(null);
  }, [registerActionHandler, snapshot, mode, frameIndex]);

  useEffect(() => {
    let active = true;
    let stopSync: (() => void) | null = null;
    const version = restoreVersion.current;
    const restoreDraft = (scope: string) => {
      try {
        const saved = window.localStorage.getItem(`kmeans-draft:v1:${scope}:${sessionId}`);
        if (!saved) return;
        const draft: unknown = JSON.parse(saved);
        if (!draft || typeof draft !== "object") return;
        const value = draft as Record<string, unknown>;
        if (!isExperimentDataset({ datasetVersion: "local-draft", points: value.points })) return;
        const candidate = {
          k: value.k, initialization: value.initialization,
          maxIterations: 100, tolerance: 0.0001,
          ...(value.initialization === "manual" ? { initialCenters: value.manualCenters } : {}),
        };
        if (!isKMeansConfiguration(candidate) || !Number.isInteger(value.seed) ||
            typeof value.seed !== "number" || value.seed < 0 || value.seed > 0xffffffff) return;
        setPoints(value.points as Point2D[]);
        restoredDraft.current = true;
        setK(candidate.k);
        setSeed(value.seed);
        setInitialization(candidate.initialization);
        setManualCenters(candidate.initialCenters ?? defaultCenters(candidate.k));
      } catch { /* A malformed local hint cannot override server state. */ }
    };
    const restoreExperiment = async (experimentId: string | null) => {
      if (!experimentId) return;
      const latest = await getAnyAlgorithmExperiment(experimentId);
      if (!active || version !== restoreVersion.current) return;
      if (latest.algorithm !== "kmeans") {
        if (!restoredDraft.current) {
          setPoints(latest.dataset.points.map((point) => ({ ...point })));
          setK(Math.min(2, latest.dataset.points.length));
          setManualCenters(defaultCenters(Math.min(2, latest.dataset.points.length)));
          setSeed(latest.randomSeed);
        }
        return;
      }
      setSnapshot(latest);
      if (!restoredDraft.current) {
        setPoints(latest.dataset.points.map((point) => ({ ...point })));
        setSeed(latest.randomSeed);
        if (isKMeansConfiguration(latest.configuration)) {
          setK(latest.configuration.k);
          setInitialization(latest.configuration.initialization);
          setManualCenters(latest.configuration.initialCenters ?? defaultCenters(latest.configuration.k));
        }
      }
      demoSessionId.current = latest.sessionId;
      setFrameIndex(latest.frames.length - 1);
      setMode("history");
    };
    void (async () => {
      try {
        if (isUuid(sessionId)) {
          const [profile, detail] = await Promise.all([me(), getSession(sessionId)]);
          if (!active) return;
          setOwnerId(profile.id);
          restoreDraft(profile.id);
          try {
            const queue = new LearningEventQueue(profile.id, sessionId, window.localStorage);
            queue.setServerNextSequence(detail.nextEventSequence);
            eventQueue.current = queue;
            setPendingEvents(queue.pendingCount);
            stopSync = queue.start((pending, failure) => {
              if (!active) return;
              setPendingEvents(pending);
              setSyncError(failure ?? null);
            });
          } catch (failure) {
            setSyncError(errorMessage(failure));
          }
          await restoreExperiment(detail.latestExperimentId);
        } else {
          setOwnerId("demo");
          restoreDraft("demo");
          let experimentId: string | null = null;
          try { experimentId = window.localStorage.getItem(`kmeans-experiment:${sessionId}`); }
          catch { /* Browser storage is optional for demo mode. */ }
          await restoreExperiment(experimentId);
        }
      } catch (failure) {
        if (active && version === restoreVersion.current) {
          setError(errorMessage(failure));
        }
      } finally {
        if (active) setRestoring(false);
      }
    })();
    return () => {
      active = false;
      stopSync?.();
      eventQueue.current = null;
    };
  }, [sessionId]);

  useEffect(() => {
    if (restoring || !ownerId || mode !== "draft") return;
    try {
      window.localStorage.setItem(
        `kmeans-draft:v1:${ownerId}:${sessionId}`,
        JSON.stringify({ points, k, seed, initialization, manualCenters }),
      );
    } catch { /* Keep the active draft even when local storage is unavailable. */ }
  }, [restoring, ownerId, sessionId, mode, points, k, seed, initialization, manualCenters]);

  const selectedFrame = mode === "history" ? snapshot?.frames[frameIndex] : undefined;
  useEffect(() => {
    if (!selectedFrame) {
      onTutorFrameChange(null);
      return;
    }
    onTutorFrameChange({
      experimentId: selectedFrame.experimentId,
      experimentVersion: selectedFrame.experimentVersion,
      frameId: selectedFrame.frameId,
    });
    return () => onTutorFrameChange(null);
  }, [selectedFrame, onTutorFrameChange]);
  const frame: KMeansFramePayload | null = selectedFrame && isKMeansFramePayload(selectedFrame.payload)
    ? selectedFrame.payload as KMeansFramePayload : null;
  const visiblePoints = mode === "history" && snapshot ? snapshot.dataset.points : points;
  const selectedPoint = points.find((point) => point.id === selectedPointId);
  const centers = mode === "draft"
    ? initialization === "manual" ? manualCenters : []
    : frame && "centers" in frame ? frame.centers : [];
  const assignments = frame && "assignments" in frame ? frame.assignments : [];
  const assignedCenter = new Map(assignments.map((item) => [item.pointId, item.selectedCenterId]));
  const canAdvance = snapshot && mode === "history" && frame?.phase !== "converged";
  const playbackAvailable = snapshot && snapshot.frames.length > 1 && mode === "history";
  const playbackActive = playing && mode === "history" && !!snapshot && frameIndex < snapshot.frames.length - 1;
  const newPointValid = Number.isFinite(newPointX) && Number.isFinite(newPointY) &&
    newPointX >= 0 && newPointX <= 100 && newPointY >= 0 && newPointY <= 100;

  useEffect(() => {
    onActivityChange(playbackActive || busy);
    return () => onActivityChange(false);
  }, [playbackActive, busy, onActivityChange]);

  useEffect(() => {
    if (!playbackActive) return;
    const nextIndex = frameIndex + 1;
    const timer = window.setTimeout(() => {
      setFrameIndex(nextIndex);
      if (nextIndex >= (snapshot?.frames.length ?? 0) - 1) setPlaying(false);
    }, 600);
    return () => window.clearTimeout(timer);
  }, [playbackActive, frameIndex, snapshot?.frames.length]);

  function canvasPoint(event: PointerEvent<SVGSVGElement>): { x: number; y: number } | null {
    const svg = svgRef.current;
    const matrix = svg?.getScreenCTM();
    if (!svg || !matrix) return null;
    const point = svg.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const local = point.matrixTransform(matrix.inverse());
    return {
      x: Math.round(Math.max(0, Math.min(100, local.x)) * 10) / 10,
      y: Math.round(Math.max(0, Math.min(100, local.y)) * 10) / 10,
    };
  }

  function startDrag(event: PointerEvent<SVGElement>, target: DragTarget) {
    if (mode !== "draft") return;
    event.stopPropagation();
    svgRef.current?.setPointerCapture(event.pointerId);
    setDrag(target);
    if (target.kind === "point") setSelectedPointId(target.id);
  }

  function moveDrag(event: PointerEvent<SVGSVGElement>) {
    if (!drag || mode !== "draft") return;
    const coordinate = canvasPoint(event);
    if (!coordinate) return;
    const update = (items: Point2D[]) => items.map((item) =>
      item.id === drag.id ? { ...item, ...coordinate } : item);
    if (drag.kind === "point") setPoints(update);
    else setManualCenters(update);
  }

  function addPointAt(coordinate: { x: number; y: number }) {
    if (mode !== "draft" || points.length >= 500 ||
        !Number.isFinite(coordinate.x) || !Number.isFinite(coordinate.y) ||
        coordinate.x < 0 || coordinate.x > 100 || coordinate.y < 0 || coordinate.y > 100) return;
    const ids = new Set(points.map((point) => point.id));
    let number = 1;
    while (ids.has(`p${number}`)) number += 1;
    setPoints([...points, { id: `p${number}`, ...coordinate }]);
    setSelectedPointId(`p${number}`);
  }

  function addPoint(event: PointerEvent<SVGSVGElement>) {
    if (mode !== "draft" || event.target !== event.currentTarget) return;
    const coordinate = canvasPoint(event);
    if (coordinate) addPointAt(coordinate);
  }

  function updateK(value: number, pointCount = points.length) {
    const next = Math.max(1, Math.min(10, pointCount, value));
    setK(next);
    setManualCenters((current) => defaultCenters(next).map((center, index) => current[index] ?? center));
  }

  function handleFailure(failure: unknown) {
    setError(errorMessage(failure));
    setPlaying(false);
    if (failure instanceof ExperimentApiError && failure.status === 409 && snapshot) {
      void getExperiment(snapshot.experimentId).then(setConflict).catch(() => undefined);
    }
  }

  function recordEvent(action: "initialized" | "step" | "run" | "reset", experimentId: string, version: number, frameCount: number) {
    const queue = eventQueue.current;
    if (!queue) return;
    try {
      queue.enqueue({
        eventType: `experiment.${action}`,
        target: experimentId,
        payload: { frameCount },
        experimentVersion: version,
        viewState: {
          route: `/lab/${sessionId}`,
          visible: !document.hidden,
          focusedPanel: "workbench",
          selectedObjectIds: selectedPointId ? [selectedPointId] : [],
          animationState: playbackActive ? "playing" : "idle",
          typing: false,
        },
        source: "student",
      });
      setPendingEvents(queue.pendingCount);
    } catch (failure) {
      setSyncError(errorMessage(failure));
    }
  }

  function recordSemanticEvent(eventType: string, payload: JsonObject, focusedPanel: string) {
    const queue = eventQueue.current;
    if (!queue || !snapshot) return;
    try {
      queue.enqueue({
        eventType, target: snapshot.experimentId, payload, experimentVersion: snapshot.version,
        viewState: {
          route: `/lab/${sessionId}`, visible: !document.hidden, focusedPanel,
          selectedObjectIds: selectedPointId ? [selectedPointId] : [],
          animationState: playbackActive ? "playing" : "idle", typing: false,
        },
        source: "student",
      });
      setPendingEvents(queue.pendingCount);
    } catch (failure) { setSyncError(errorMessage(failure)); }
  }

  function recordParameter(name: "k" | "seed" | "initialization", value: string | number) {
    if (!snapshot) return;
    const baseline = lastParameterEvent.current[name] ??
      (name === "seed" ? snapshot.randomSeed : snapshot.configuration[name]);
    if (value === baseline) return;
    lastParameterEvent.current[name] = value;
    recordSemanticEvent("parameter.changed", { name, value }, "controls");
  }

  async function initialize() {
    if (isUuid(sessionId) && !ownerId) {
      setError("学习会话尚未恢复，请登录后重试。");
      return;
    }
    restoreVersion.current += 1;
    setBusy(true);
    setError(null);
    setConflict(null);
    try {
      if (!Number.isInteger(seed) || seed < 0 || seed > 0xffffffff) {
        throw new Error("随机种子必须是 0 到 4294967295 之间的整数。");
      }
      if (!demoSessionId.current) demoSessionId.current = isUuid(sessionId) ? sessionId : crypto.randomUUID();
      const configuration: KMeansConfiguration = {
        k, initialization, maxIterations: 100, tolerance: 0.0001,
        ...(initialization === "manual" ? { initialCenters: manualCenters } : {}),
      };
      const signature = JSON.stringify({ sessionId: demoSessionId.current, points, seed, configuration });
      if (!pendingInitialization.current || pendingInitialization.current.signature !== signature) {
        pendingInitialization.current = {
          signature,
          input: {
            sessionId: demoSessionId.current,
            dataset: { datasetVersion: crypto.randomUUID(), points },
            preprocessVersion: "none-v1",
            randomSeed: seed,
            configuration,
          },
          key: crypto.randomUUID(),
        };
      }
      const pending = pendingInitialization.current;
      const created = await initializeExperiment(pending.input, pending.key);
      pendingInitialization.current = null;
      try { window.localStorage.setItem(`kmeans-experiment:${sessionId}`, created.experimentId); }
      catch { /* In-memory experiment remains usable in this tab. */ }
      setSnapshot(created);
      recordEvent("initialized", created.experimentId, created.version, created.frames.length);
      setFrameIndex(0);
      setMode("history");
      setPlaying(false);
    } catch (failure) {
      if (!(failure instanceof ExperimentApiError && failure.code === "NETWORK_ERROR")) {
        pendingInitialization.current = null;
      }
      handleFailure(failure);
    } finally {
      setBusy(false);
    }
  }

  async function command(action: "step" | "run" | "reset") {
    if (!snapshot || busy) return;
    setBusy(true);
    setError(null);
    setConflict(null);
    setPlaying(false);
    try {
      const result = action === "step"
        ? await stepExperiment(snapshot.experimentId, snapshot.version)
        : action === "reset"
          ? await resetExperiment(snapshot.experimentId, snapshot.version)
          : await runExperiment(snapshot.experimentId, snapshot.version);
      const frames: ExperimentFrame[] = "frame" in result ? [result.frame] : result.frames;
      if (result.version <= snapshot.version || frames.some((item) =>
        item.experimentId !== snapshot.experimentId ||
        item.experimentVersion !== result.version ||
        item.datasetVersion !== snapshot.dataset.datasetVersion)) {
        throw new ExperimentApiError(0, "INVALID_RESPONSE", "实验服务返回了不一致的版本或帧。");
      }
      setSnapshot({ ...snapshot, version: result.version, frames: [...snapshot.frames, ...frames] });
      recordEvent(action, snapshot.experimentId, result.version, frames.length);
      setFrameIndex(snapshot.frames.length);
      setPlaying(action === "run" && frames.length > 1);
    } catch (failure) {
      handleFailure(failure);
    } finally {
      setBusy(false);
    }
  }

  function editDraft() {
    if (snapshot && !restoredDraft.current) {
      setPoints(snapshot.dataset.points.map((point) => ({ ...point })));
      const currentConfig = snapshot.configuration;
      if (typeof currentConfig.k === "number") updateK(currentConfig.k, snapshot.dataset.points.length);
    }
    setPlaying(false);
    setMode("draft");
    restoredDraft.current = true;
    setError(null);
  }

  function useLatest() {
    if (!conflict) return;
    setSnapshot(conflict);
    setFrameIndex(conflict.frames.length - 1);
    setMode("history");
    setConflict(null);
    setError(null);
  }

  return (
    <div className="lab-layout">
      <aside className="lab-sidebar panel" aria-label="实验参数">
        <p className="eyebrow">实验设置</p>
        <h2>准备数据</h2>
        <p className="muted">点击画布空白处添加点，拖动或输入坐标调整位置。编辑后重新初始化会保留旧实验帧。</p>
        {mode === "draft" && <>
          <div className="lab-coordinate-row">
            <label>新点 X<input type="number" min={0} max={100} value={newPointX}
              onChange={(event) => setNewPointX(Number(event.target.value))} /></label>
            <label>新点 Y<input type="number" min={0} max={100} value={newPointY}
              onChange={(event) => setNewPointY(Number(event.target.value))} /></label>
          </div>
          <button type="button" disabled={busy || points.length >= 500 || !newPointValid}
            onClick={() => addPointAt({ x: newPointX, y: newPointY })}>添加坐标点</button>
          {selectedPoint && <div className="lab-coordinate-row">
            <label>{selectedPoint.id} X<input type="number" min={0} max={100} value={selectedPoint.x}
              onChange={(event) => setPoints((current) => current.map((point) =>
                point.id === selectedPoint.id ? {
                  ...point, x: boundedCoordinate(Number(event.target.value)),
                } : point))} /></label>
            <label>{selectedPoint.id} Y<input type="number" min={0} max={100} value={selectedPoint.y}
              onChange={(event) => setPoints((current) => current.map((point) =>
                point.id === selectedPoint.id ? {
                  ...point, y: boundedCoordinate(Number(event.target.value)),
                } : point))} /></label>
          </div>}
        </>}
        <label>簇数 K
          <input type="number" min={1} max={Math.min(10, points.length)} value={k}
            disabled={mode !== "draft" || busy}
            onChange={(event) => updateK(Number(event.target.value) || 1)}
            onBlur={() => recordParameter("k", k)} />
        </label>
        <label>随机种子
          <input type="number" min={0} max={0xffffffff} value={seed}
            disabled={mode !== "draft" || busy}
            onChange={(event) => setSeed(Number(event.target.value))}
            onBlur={() => recordParameter("seed", seed)} />
        </label>
        <label>初始化
          <SelectField value={initialization} disabled={mode !== "draft" || busy}
            onChange={(next) => {
              const value = next as KMeansConfiguration["initialization"];
              setInitialization(value);
              recordParameter("initialization", value);
            }}>
            <option value="kmeans++">K-Means++</option>
            <option value="random">随机中心</option>
            <option value="manual">手动中心</option>
          </SelectField>
        </label>
        {initialization === "manual" && mode === "draft" && <>
          <p className="muted">拖动菱形中心或输入坐标设定初始位置。</p>
          {manualCenters.map((center) => <div key={center.id} className="lab-coordinate-row">
            <label>{center.id} X<input type="number" min={0} max={100} value={center.x}
              onChange={(event) => setManualCenters((current) => current.map((item) =>
                item.id === center.id ? {
                  ...item, x: boundedCoordinate(Number(event.target.value)),
                } : item))} /></label>
            <label>{center.id} Y<input type="number" min={0} max={100} value={center.y}
              onChange={(event) => setManualCenters((current) => current.map((item) =>
                item.id === center.id ? {
                  ...item, y: boundedCoordinate(Number(event.target.value)),
                } : item))} /></label>
          </div>)}
        </>}
        <div className="lab-button-row">
          <button type="button" onClick={() => void initialize()}
            disabled={busy || restoring || mode !== "draft" || (isUuid(sessionId) && !ownerId)}>
            初始化新实验
          </button>
          <button type="button" onClick={editDraft} disabled={busy || mode === "draft"}>
            编辑新草稿
          </button>
        </div>
        <button type="button" disabled={mode !== "draft" || !selectedPointId || busy || points.length <= 1}
          onClick={() => {
            setPoints((current) => current.filter((point) => point.id !== selectedPointId));
            setSelectedPointId(null);
            if (k >= points.length) updateK(points.length - 1);
          }}>
          删除选中点
        </button>
        <p className="muted">当前草稿 {points.length}/500 点。{isUuid(sessionId) ? "登录会话中的实验由服务端保存。" : "内存演示模式下，API 重启后实验会失效。"}</p>
      </aside>

      <section className="lab-main panel" aria-label="K-Means 实验">
        <div className="lab-heading">
          <div><p className="eyebrow">K-Means · 可视化工作台</p><h1>{mode === "draft" ? "编辑数据与初始中心" : phaseLabel(frame?.phase ?? "idle")}</h1></div>
          <span className="lab-badge">{mode === "draft" ? "未提交草稿" : `实验版本 ${snapshot?.version}`}</span>
        </div>
        {error && <p className="lab-error" role="alert">{error}</p>}
        {suggestionNote && <p role="status">{suggestionNote}</p>}
        {ownerId && ownerId !== "demo" && <p role="status">学习事件待同步：{pendingEvents} 条{syncError ? `；${syncError}` : ""}</p>}
        {restoring && <p role="status">正在恢复会话与实验快照…</p>}
        {!restoring && isUuid(sessionId) && !ownerId &&
          <p className="lab-error">请先登录以恢复此会话。<a href={`/login?returnTo=${encodeURIComponent(`/lab/${sessionId}`)}`}>前往登录</a></p>}
        {conflict && <div className="lab-error" role="alert">
          <p>实验已在其他位置更新。可以载入最新快照，或保留草稿并重新初始化。</p>
          <button type="button" onClick={useLatest}>载入最新状态</button>
          <button type="button" onClick={() => { setConflict(null); editDraft(); }}>保留草稿</button>
        </div>}
        <svg ref={svgRef} className="lab-canvas" viewBox="0 0 100 100" role="group"
          aria-label="二维聚类实验画布" onPointerDown={addPoint}
          onPointerMove={moveDrag} onPointerUp={() => setDrag(null)}
          onPointerCancel={() => setDrag(null)}>
          <path d="M 0 50 H 100 M 50 0 V 100" stroke="#e2e8f0" strokeWidth=".25" />
          {visiblePoints.map((point) => {
            const assigned = assignedCenter.get(point.id);
            const cluster = assigned ? Number(assigned.slice(1)) - 1 : -1;
            return <circle key={point.id} cx={point.x} cy={point.y} r="1.8"
              fill={clusterColors[cluster] ?? "#64748b"}
              stroke={selectedPointId === point.id ? "#111827" : "#fff"}
              strokeWidth={selectedPointId === point.id ? "1.2" : ".55"}
              tabIndex={0} role="button" aria-pressed={selectedPointId === point.id}
              aria-label={`点 ${point.id}，坐标 ${point.x}, ${point.y}`}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  setSelectedPointId(point.id);
                }
              }}
              onPointerDown={(event) => startDrag(event, { kind: "point", id: point.id })}>
              <title>{`${point.id} (${point.x}, ${point.y})`}</title>
            </circle>;
          })}
          {centers.map((center, index) => <g key={center.id}
            transform={`translate(${center.x} ${center.y})`}
            onPointerDown={(event) => startDrag(event, { kind: "center", id: center.id })}>
            <path d="M 0 -3 L 3 0 L 0 3 L -3 0 Z" fill={clusterColors[index]}
              stroke="#111827" strokeWidth=".6" />
            <title>{`${center.id} (${center.x}, ${center.y})`}</title>
          </g>)}
        </svg>
        <div className="lab-button-row" aria-label="实验控制">
          <button type="button" disabled={!canAdvance || busy} onClick={() => void command("step")}>单步执行</button>
          <button type="button" disabled={!canAdvance || busy} onClick={() => void command("run")}>运行至结束</button>
          <button type="button" disabled={!playbackAvailable || busy}
            onClick={() => { if (frameIndex >= (snapshot?.frames.length ?? 1) - 1) setFrameIndex(0); setPlaying(!playbackActive); }}>
            {playbackActive ? "暂停播放" : "播放帧"}
          </button>
          <button type="button" disabled={!snapshot || busy || mode !== "history" || frameIndex === 0}
            onClick={() => { setPlaying(false); setFrameIndex((index) => index - 1); }}>回退查看</button>
          <button type="button" disabled={!snapshot || busy || mode !== "history"}
            onClick={() => void command("reset")}>重置运行</button>
        </div>
        {snapshot && mode === "history" && <>
          <label className="lab-timeline-label" htmlFor="frame-timeline">时间轴：第 {frameIndex + 1} / {snapshot.frames.length} 帧</label>
          <input id="frame-timeline" className="lab-timeline" type="range" min={0}
            max={snapshot.frames.length - 1} value={frameIndex}
            onChange={(event) => { setPlaying(false); setFrameIndex(Number(event.target.value)); }} />
          <details aria-label="当前帧指标" onToggle={(event) => {
            if (event.currentTarget.open) recordSemanticEvent("metric.viewed", { metric: "frame_metrics" }, "metrics");
          }}>
            <summary>查看当前帧指标</summary>
            <div className="lab-metrics">
            <div><span>阶段</span><strong>{phaseLabel(frame?.phase ?? "idle")}</strong></div>
            <div><span>迭代</span><strong>{frame?.iteration ?? 0}</strong></div>
            <div><span>SSE</span><strong>{frame && "sse" in frame ? frame.sse.toFixed(3) : "尚未计算"}</strong></div>
            <div><span>最大中心位移</span><strong>{frame && "maxCenterShift" in frame ? frame.maxCenterShift.toFixed(3) : "尚未计算"}</strong></div>
            </div>
          </details>
          {frame?.phase === "converged" && <p className="muted">
            结束原因：{frame.terminationReason}；{frame.converged ? "满足收敛条件" : "达到最大迭代次数，未确认收敛"}。
          </p>}
        </>}
        <details className="lab-data-table"><summary>查看当前画布点坐标与归属</summary>
          <table><thead><tr><th>点</th><th>X</th><th>Y</th><th>归属</th></tr></thead>
            <tbody>{visiblePoints.map((point) => <tr key={point.id}><td>{point.id}</td>
              <td>{point.x}</td><td>{point.y}</td><td>{assignedCenter.get(point.id) ?? "待计算"}</td>
            </tr>)}</tbody></table>
        </details>
      </section>
    </div>
  );
}
