import { describe, expect, it } from "vitest";

import {
  isAgglomerativeConfiguration,
  isAgglomerativeFramePayload,
  isDBSCANConfiguration,
  isDBSCANFramePayload,
  isFuzzyCMeansConfiguration,
  isFuzzyCMeansFramePayload,
  isGMMConfiguration,
  isGMMFramePayload,
  isSpectralConfiguration,
  isSpectralFramePayload,
} from "../../../packages/contracts/src/algorithms";
import fixtures from "../../../packages/contracts/fixtures/algorithm-frames.json";
import keyStages from "../../../packages/contracts/fixtures/key-stage-frames.json";
import { isRunExperimentResponse } from "../../../packages/contracts/src/experiments";

describe("density and hierarchy shared contracts", () => {
  it("accepts the Python golden frames", () => {
    expect(isDBSCANFramePayload(fixtures.dbscan)).toBe(true);
    expect(isAgglomerativeFramePayload(fixtures.agglomerative)).toBe(true);
  });

  it("rejects algorithm configuration and phase mismatches", () => {
    expect(isDBSCANConfiguration({ eps: 0.2, minSamples: 3 })).toBe(true);
    expect(isDBSCANConfiguration({ eps: 0, minSamples: 3 })).toBe(false);
    expect(isAgglomerativeConfiguration({ k: 2, linkage: "average" })).toBe(true);
    expect(isAgglomerativeConfiguration({ k: 2, linkage: "ward" })).toBe(false);
    expect(isDBSCANFramePayload({ ...fixtures.dbscan, points: [{ id: "p1", status: "unknown", clusterId: null }] })).toBe(false);
    expect(isAgglomerativeFramePayload({ ...fixtures.agglomerative, cutK: 0 })).toBe(false);
  });

  it("requires a continuation reason for a bounded run", () => {
    const base = {
      version: 2,
      frames: [],
      converged: false,
      terminationReason: "frame_limit",
    };
    expect(isRunExperimentResponse(base)).toBe(false);
  });
});

describe("key-stage shared contracts", () => {
  it("accepts all fixed Python stages and their specialized configurations", () => {
    expect(keyStages.gmm.every(isGMMFramePayload)).toBe(true);
    expect(keyStages.spectral.every(isSpectralFramePayload)).toBe(true);
    expect(keyStages.fuzzy_cmeans.every(isFuzzyCMeansFramePayload)).toBe(true);
    expect(isGMMConfiguration({ k: 2, maxIterations: 20, tolerance: 1e-5, regularization: 0.001 })).toBe(true);
    expect(isSpectralConfiguration({ k: 2, nNeighbors: 2, sigma: 1, maxIterations: 20 })).toBe(true);
    expect(isFuzzyCMeansConfiguration({ k: 2, fuzzifier: 2, maxIterations: 20, tolerance: 1e-5 })).toBe(true);
  });

  it("rejects false teaching claims in probabilities and stage evidence", () => {
    const expected = keyStages.gmm.find((frame) => frame.phase === "expectation");
    const fuzzy = keyStages.fuzzy_cmeans.find((frame) => frame.phase === "membership_update");
    const graph = keyStages.spectral.find((frame) => frame.phase === "similarity_graph");
    expect(isGMMFramePayload({ ...expected, responsibilities: [{ pointId: "p1", values: [0.8, 0.8] }] })).toBe(false);
    expect(isFuzzyCMeansFramePayload({ ...fuzzy, objective: -1 })).toBe(false);
    expect(isSpectralFramePayload({ ...graph, graphType: "raw_distance" })).toBe(false);
  });

  it("distinguishes iteration exhaustion from numerical convergence", () => {
    const gmm = keyStages.gmm.find((frame) => frame.phase === "complete");
    const fuzzy = keyStages.fuzzy_cmeans.find((frame) => frame.phase === "complete");
    expect(isGMMFramePayload({
      ...gmm,
      converged: false,
      terminationReason: "max_iterations",
    })).toBe(true);
    expect(isGMMFramePayload({
      ...gmm,
      converged: true,
      terminationReason: "max_iterations",
    })).toBe(false);
    expect(isFuzzyCMeansFramePayload({
      ...fuzzy,
      converged: false,
      terminationReason: "max_iterations",
    })).toBe(true);
    expect(isFuzzyCMeansFramePayload({
      ...fuzzy,
      converged: true,
      terminationReason: "max_iterations",
    })).toBe(false);
  });
});
