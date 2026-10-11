import {
  isAgglomerativeConfiguration,
  isDBSCANConfiguration,
  isExperimentDataset,
  isFuzzyCMeansConfiguration,
  isGMMConfiguration,
  isSpectralConfiguration,
  type ExperimentSnapshotExport,
  type AlgorithmId,
  type Point2D,
} from "@clustering/contracts";

import type { OtherAlgorithmConfiguration, OtherAlgorithmId } from "./experiments";

export interface OtherAlgorithmDraft {
  points: Point2D[];
  configuration: OtherAlgorithmConfiguration;
  seed: number;
}

export function restoredSessionAlgorithm(
  snapshot: ExperimentSnapshotExport,
  available: readonly AlgorithmId[],
): AlgorithmId | null {
  return available.includes(snapshot.algorithm) ? snapshot.algorithm : null;
}

export function isOtherAlgorithmConfiguration(
  algorithm: OtherAlgorithmId,
  value: unknown,
): value is OtherAlgorithmConfiguration {
  switch (algorithm) {
    case "dbscan": return isDBSCANConfiguration(value);
    case "agglomerative": return isAgglomerativeConfiguration(value);
    case "gmm": return isGMMConfiguration(value);
    case "spectral": return isSpectralConfiguration(value);
    case "fuzzy_cmeans": return isFuzzyCMeansConfiguration(value);
  }
}

export function parseOtherAlgorithmDraft(
  raw: string | null,
  algorithm: OtherAlgorithmId,
): OtherAlgorithmDraft | null {
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return null;
    const value = parsed as { points?: unknown; configuration?: unknown; seed?: unknown };
    if (!isExperimentDataset({ datasetVersion: "local-draft", points: value.points }) ||
      !isOtherAlgorithmConfiguration(algorithm, value.configuration) ||
      typeof value.seed !== "number" || !Number.isInteger(value.seed) ||
      value.seed < 0 || value.seed > 0xffffffff) return null;
    const points = value.points as Point2D[];
    return {
      points: points.map((point) => ({ ...point })),
      configuration: { ...value.configuration } as OtherAlgorithmConfiguration,
      seed: value.seed,
    };
  } catch {
    return null;
  }
}

export function draftFromOtherAlgorithmSnapshot(
  snapshot: ExperimentSnapshotExport,
  algorithm: OtherAlgorithmId,
): OtherAlgorithmDraft | null {
  if (snapshot.algorithm !== algorithm ||
    !isOtherAlgorithmConfiguration(algorithm, snapshot.configuration)) return null;
  return {
    points: snapshot.dataset.points.map((point) => ({ ...point })),
    configuration: { ...snapshot.configuration } as OtherAlgorithmConfiguration,
    seed: snapshot.randomSeed,
  };
}
