import { expect, test } from "@playwright/test";

test.describe("TEST-008 断网与恢复", () => {
  test("离线时初始化失败给出可恢复提示，恢复网络后草稿保留并可重试", async ({ page }) => {
    await page.goto("/lab/demo");
    const canvas = page.locator('[aria-label="二维聚类实验画布"]');
    await expect(canvas).toBeVisible();
    await expect(page.getByText("正在恢复会话与实验快照")).toBeHidden();
    const countBefore = await canvas.locator("circle").count();

    await page.context().setOffline(true);
    await page.getByRole("button", { name: "初始化新实验" }).click();
    await expect(page.locator("p.lab-error")).toBeVisible();
    await expect(canvas.locator("circle")).toHaveCount(countBefore);
    await expect(page.getByRole("button", { name: "初始化新实验" })).toBeEnabled();

    await page.context().setOffline(false);
    await page.getByRole("button", { name: "初始化新实验" }).click();
    await expect(page.getByText(/实验版本/)).toBeVisible({ timeout: 15_000 });
  });

  test("语义事件离线队列与补传", () => {
    test.skip(
      true,
      "完整 TEST-008 依赖持久化模式 + 登录账号（任务包 B，TASK-005/016–018）。"
      + "当前内存演示模式（/lab/demo）不上报待同步事件队列，"
      + "待 PostgreSQL 候选验收后在本文件补全：离线操作→隐藏→恢复→只补传缺口事件。",
    );
  });
});
