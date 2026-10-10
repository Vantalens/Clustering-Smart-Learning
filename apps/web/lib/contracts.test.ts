import { describe, expect, it } from "vitest";

import {
  isExperimentFrame,
  isExperimentSnapshotExport,
  isKMeansConfiguration,
  isKMeansFramePayload,
  isLearningEvent,
  isTeachingAction,
  isTutorStreamEvent,
  type TeachingActionPayload,
} from "@clustering/contracts";
import invalidContracts from "../../../packages/contracts/fixtures/invalid-public-contracts.json";
import validContracts from "../../../packages/contracts/fixtures/valid-public-contracts.json";

function actionLabel(action: TeachingActionPayload): string {
  switch (action.type) {
    case "highlight_points":
    case "highlight_centroids":
    case "show_distance_lines":
    case "focus_iteration":
    case "show_metric":
    case "pause_animation":
    case "create_prediction_prompt":
    case "suggest_parameter":
    case "suggest_scenario":
      return action.type;
    default: {
      const exhaustive: never = action;
      return exhaustive;
    }
  }
}

const allActionPayloads = [
  { type: "highlight_points", pointIds: ["p1"] },
  { type: "highlight_centroids", centroidIds: ["c1"] },
  { type: "show_distance_lines", pointIds: ["p1"] },
  { type: "focus_iteration", iteration: 0 },
  { type: "show_metric", metric: "inertia" },
  { type: "pause_animation" },
  { type: "create_prediction_prompt", prompt: "先预测中心移动方向" },
  { type: "suggest_parameter", name: "k", value: 3, reason: "比较不同 K" },
  { type: "suggest_scenario", scenarioId: "outlier-v1", reason: "观察异常值" },
] as const satisfies readonly TeachingActionPayload[];

describe("public contract golden fixtures", () => {
  it("accepts the shared valid payloads", () => {
    expect(isExperimentFrame(validContracts.experimentFrame)).toBe(true);
    expect(isExperimentSnapshotExport(validContracts.experimentSnapshot)).toBe(true);
    expect(isLearningEvent(validContracts.learningEvent)).toBe(true);
    expect(validContracts.teachingActions.every(isTeachingAction)).toBe(true);
    expect(validContracts.tutorStreamEvents.every(isTutorStreamEvent)).toBe(true);
  });

  it("rejects every shared invalid payload", () => {
    const guards: Record<string, (value: unknown) => boolean> = {
      experimentFrame: isExperimentFrame,
      learningEvent: isLearningEvent,
      teachingAction: isTeachingAction,
      tutorStreamEvent: isTutorStreamEvent,
    };

    for (const testCase of invalidContracts) {
      expect(guards[testCase.contract](testCase.payload), testCase.reason).toBe(false);
    }
  });

  it("rejects non-finite numbers", () => {
    expect(
      isExperimentFrame({
        ...validContracts.experimentFrame,
        payload: { score: Number.NaN },
      }),
    ).toBe(false);
    expect(
      isExperimentSnapshotExport({
        ...validContracts.experimentSnapshot,
        dataset: {
          ...validContracts.experimentSnapshot.dataset,
          points: [{ id: "p1", x: Number.POSITIVE_INFINITY, y: 0 }],
        },
      }),
    ).toBe(false);
  });

  it("validates K-Means configuration and phase payloads", () => {
    expect(
      isKMeansConfiguration({
        k: 2,
        initialization: "kmeans++",
        maxIterations: 20,
        tolerance: 0.0001,
      }),
    ).toBe(true);
    expect(isKMeansConfiguration({ k: 11, initialization: "random", maxIterations: 20, tolerance: 0 })).toBe(
      false,
    );
    const manual = {
      k: 2,
      initialization: "manual",
      initialCenters: [{ id: "c1", x: 0, y: 0 }, { id: "c2", x: 10, y: 10 }],
      maxIterations: 20,
      tolerance: 0.0001,
    };
    expect(isKMeansConfiguration(manual)).toBe(true);
    expect(isKMeansConfiguration({ ...manual, initialCenters: manual.initialCenters.slice(0, 1) })).toBe(false);
    expect(isKMeansFramePayload({ phase: "idle", iteration: 0 })).toBe(true);
    expect(
      isKMeansFramePayload({
        phase: "initialized",
        iteration: 0,
        centers: [{ id: "c1", x: 0, y: 0, sourcePointId: "p1" }],
      }),
    ).toBe(true);
    expect(isKMeansFramePayload({ phase: "initialized", iteration: 0, centers: [] })).toBe(false);
    const validAssignment = {
      pointId: "p1",
      selectedCenterId: "c1",
      distances: [{ centerId: "c1", squaredDistance: 0 }],
    };
    const validUpdate = {
      phase: "update",
      iteration: 1,
      centers: [{ id: "c1", x: 0, y: 0, sourcePointId: "p1" }],
      assignments: [validAssignment],
      sse: 0,
      labelsChanged: false,
      centerShifts: [0],
      maxCenterShift: 0,
      emptyClusterReseeds: [],
    };
    expect(isKMeansFramePayload(validUpdate)).toBe(true);
    expect(isKMeansFramePayload({ ...validUpdate, sse: "bad" })).toBe(false);
    expect(isKMeansFramePayload({ ...validUpdate, labelsChanged: {} })).toBe(false);
    expect(isKMeansFramePayload({ ...validUpdate, emptyClusterReseeds: [null] })).toBe(false);
  });

  it("keeps the teaching action union exhaustive", () => {
    expect(allActionPayloads.map(actionLabel)).toEqual(allActionPayloads.map((action) => action.type));
  });

  it("requires a complete experiment and frame anchor for every teaching action", () => {
    const action = validContracts.teachingActions[0];
    const withoutExperiment: Record<string, unknown> = { ...action };
    const withoutFrame: Record<string, unknown> = { ...action };
    delete withoutExperiment.experimentId;
    delete withoutFrame.frameId;
    expect(isTeachingAction(withoutExperiment)).toBe(false);
    expect(isTeachingAction(withoutFrame)).toBe(false);
  });
});
