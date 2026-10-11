import { describe, expect, it } from "vitest";

import validContracts from "../../../packages/contracts/fixtures/valid-public-contracts.json";
import type { ExperimentSnapshotExport } from "@clustering/contracts";

import {
  draftFromOtherAlgorithmSnapshot,
  parseOtherAlgorithmDraft,
  restoredSessionAlgorithm,
} from "./labRecovery";

const points = [
  { id: "p1", x: 1, y: 2 },
  { id: "p2", x: 8, y: 9 },
];

describe("algorithm lab recovery policy", () => {
  it("keeps a valid unsubmitted local draft separate from server history", () => {
    const draft = parseOtherAlgorithmDraft(JSON.stringify({
      points,
      configuration: { eps: 3.25, minSamples: 2 },
      seed: 99,
    }), "dbscan");

    expect(draft).toEqual({
      points,
      configuration: { eps: 3.25, minSamples: 2 },
      seed: 99,
    });
  });

  it("rejects a draft whose configuration belongs to another algorithm", () => {
    expect(parseOtherAlgorithmDraft(JSON.stringify({
      points,
      configuration: { k: 2, linkage: "average" },
      seed: 7,
    }), "dbscan")).toBeNull();
  });

  it("copies non-default server parameters into a new editable draft", () => {
    const snapshot = {
      ...validContracts.experimentSnapshot,
      algorithm: "spectral",
      randomSeed: 2468,
      dataset: { datasetVersion: "server-v2", points },
      configuration: { k: 2, nNeighbors: 1, sigma: 4.75, maxIterations: 37 },
    } as unknown as ExperimentSnapshotExport;

    const draft = draftFromOtherAlgorithmSnapshot(snapshot, "spectral");

    expect(draft).toEqual({
      points,
      configuration: { k: 2, nNeighbors: 1, sigma: 4.75, maxIterations: 37 },
      seed: 2468,
    });
    expect(Object.is(draft?.points, snapshot.dataset.points)).toBe(false);
    expect(Object.is(draft?.configuration, snapshot.configuration)).toBe(false);
  });

  it("restores the latest server algorithm when it is available", () => {
    const snapshot = {
      ...validContracts.experimentSnapshot,
      algorithm: "gmm",
    } as unknown as ExperimentSnapshotExport;

    expect(restoredSessionAlgorithm(snapshot, ["kmeans", "gmm", "spectral"])).toBe("gmm");
    expect(restoredSessionAlgorithm(snapshot, ["kmeans", "spectral"])).toBeNull();
  });
});
