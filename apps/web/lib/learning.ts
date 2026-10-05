import { isLearningMap, isReviewPage, type LearningMap, type ReviewPage } from "@clustering/contracts";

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
