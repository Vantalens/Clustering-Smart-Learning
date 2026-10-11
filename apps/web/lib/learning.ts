import {
  isAssessmentAttempt,
  isAssessmentOutcome,
  isAssessmentTask,
  isLearningMap,
  isReviewPage,
  type AssessmentAttempt,
  type AssessmentOutcome,
  type AssessmentTask,
  type LearningMap,
  type ReviewPage,
} from "@clustering/contracts";

import { ApiError, request } from "./account";

export async function getLearningMap(): Promise<LearningMap> {
  const response = await request<unknown>("/learning-map", { cache: "no-store" });
  if (!isLearningMap(response)) throw new ApiError("INVALID_RESPONSE", "知识地图数据无效。", 200);
  return response;
}

export async function getReviews(cursor?: string, limit = 20): Promise<ReviewPage> {
  const parameters = new URLSearchParams({ limit: String(limit) });
  if (cursor) parameters.set("cursor", cursor);
  const response = await request<unknown>(`/reviews?${parameters}`, { cache: "no-store" });
  if (!isReviewPage(response)) throw new ApiError("INVALID_RESPONSE", "复习安排数据无效。", 200);
  return response;
}

export async function getAssessmentTask(taskId: string): Promise<AssessmentTask> {
  const response = await request<unknown>(`/learning-tasks/${encodeURIComponent(taskId)}`);
  if (!isAssessmentTask(response)) {
    throw new ApiError("INVALID_RESPONSE", "评估任务数据无效。", 200);
  }
  return response;
}

export async function startAssessment(
  taskId: string,
  sessionId: string,
  prediction: "c1" | "c2",
  idempotencyKey: string,
): Promise<AssessmentAttempt> {
  const response = await request<unknown>(
    `/learning-tasks/${encodeURIComponent(taskId)}/attempts`,
    {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify({ sessionId, prediction }),
    },
    true,
  );
  if (!isAssessmentAttempt(response)) {
    throw new ApiError("INVALID_RESPONSE", "评估运行结果无效。", 200);
  }
  return response;
}

export async function completeAssessment(
  attemptId: string,
  explanation: "nearest_center" | "largest_cluster" | "random_seed",
): Promise<AssessmentOutcome> {
  const response = await request<unknown>(
    `/learning-attempts/${encodeURIComponent(attemptId)}/complete`,
    { method: "POST", body: JSON.stringify({ explanation }) },
    true,
  );
  if (!isAssessmentOutcome(response)) {
    throw new ApiError("INVALID_RESPONSE", "评估证据结果无效。", 200);
  }
  return response;
}
