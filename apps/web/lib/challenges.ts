import { isExperimentSnapshotExport, isUuid, type ExperimentSnapshotExport } from "@clustering/contracts";
import { ApiError, request } from "./account";

export interface ChallengeItem {
  releaseId: string; caseId: string; title: string; nodeId: string; predictionPrompt: string;
  contentStatus: "approved" | "synthetic"; rubric: string[];
}
export interface ChallengeAttempt {
  attemptId: string; caseId: string; mode: "practice" | "assessment";
  status: "predicted" | "running" | "completed" | "abandoned";
  prediction: "yes" | "no" | "insufficient";
  predictionPrompt: string; rubric: string[]; contentStatus: "approved" | "synthetic" | "retired";
  result: { left: ExperimentSnapshotExport; right: ExperimentSnapshotExport;
    programTruth?: unknown; checkerVersion: string } | null;
  submission: { programScores: Record<string, number>; evidenceIds: string[];
    explanationReview: string; scoringScope: string; transferEligible?: boolean } | null;
}

export interface ActiveAssessment {
  attemptId: string; caseId: string; status: "predicted" | "running";
}
export interface ChallengeCatalog {
  items: ChallengeItem[]; activeAssessment: ActiveAssessment | null;
}

export async function getChallenges(): Promise<ChallengeCatalog> {
  const result = await request<ChallengeCatalog>("/challenges");
  if (!Array.isArray(result.items) || result.items.some((item) =>
    typeof item.caseId !== "string" || !["approved", "synthetic"].includes(item.contentStatus) ||
    typeof item.predictionPrompt !== "string" || !Array.isArray(item.rubric)) ||
    (result.activeAssessment !== null && (!result.activeAssessment ||
      !isUuid(result.activeAssessment.attemptId) || typeof result.activeAssessment.caseId !== "string" ||
      !["predicted", "running"].includes(result.activeAssessment.status)))) {
    throw new ApiError("INVALID_RESPONSE", "任务目录格式错误。", 200);
  }
  return result;
}

function checked(value: ChallengeAttempt): ChallengeAttempt {
  if (!isUuid(value.attemptId) || typeof value.predictionPrompt !== "string" || !Array.isArray(value.rubric) ||
    !["approved", "synthetic", "retired"].includes(value.contentStatus) ||
    !["predicted", "running", "completed", "abandoned"].includes(value.status) ||
    (value.submission?.transferEligible !== undefined && typeof value.submission.transferEligible !== "boolean") ||
    (value.result !== null && (!isExperimentSnapshotExport(value.result.left) ||
      !isExperimentSnapshotExport(value.result.right)))) {
    throw new ApiError("INVALID_RESPONSE", "任务快照格式错误。", 200);
  }
  return value;
}

export async function startChallenge(payload: {
  sessionId: string; releaseId: string; caseId: string; mode: "practice" | "assessment";
  prediction: "yes" | "no" | "insufficient";
}, key: string): Promise<string> {
  const result = await request<{ attemptId: string }>("/challenges/attempts", {
    method: "POST", headers: { "Idempotency-Key": key }, body: JSON.stringify(payload),
  }, true);
  if (!isUuid(result.attemptId)) throw new ApiError("INVALID_RESPONSE", "任务编号格式错误。", 200);
  return result.attemptId;
}

export async function getAttempt(id: string): Promise<ChallengeAttempt> {
  return checked(await request(`/challenges/attempts/${encodeURIComponent(id)}`));
}

export async function runChallenge(id: string): Promise<ChallengeAttempt> {
  return checked(await request(`/challenges/attempts/${encodeURIComponent(id)}/run`, {
    method: "POST", body: "{}",
  }, true));
}

export async function submitChallenge(id: string, conclusion: string, explanation: string,
  evidenceFrameIds: string[]): Promise<ChallengeAttempt> {
  return checked(await request(`/challenges/attempts/${encodeURIComponent(id)}/submit`, {
    method: "POST", body: JSON.stringify({ conclusion, explanation, evidenceFrameIds }),
  }, true));
}

export async function abandonChallenge(id: string): Promise<ChallengeAttempt> {
  return checked(await request(`/challenges/attempts/${encodeURIComponent(id)}/abandon`, {
    method: "POST", body: "{}",
  }, true));
}
