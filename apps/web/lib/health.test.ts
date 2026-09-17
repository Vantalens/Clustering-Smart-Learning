import { describe, expect, it } from "vitest";

import { healthLabel } from "./health";

describe("healthLabel", () => {
  it("maps health states to user-readable labels", () => {
    expect(healthLabel("loading")).toBe("正在检查 API");
    expect(healthLabel("ready")).toBe("API 已就绪");
    expect(healthLabel("error")).toBe("API 暂不可用");
  });
});
