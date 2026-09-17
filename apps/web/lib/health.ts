export function healthLabel(status: "loading" | "ready" | "error"): string {
  if (status === "ready") return "API 已就绪";
  if (status === "error") return "API 暂不可用";
  return "正在检查 API";
}
