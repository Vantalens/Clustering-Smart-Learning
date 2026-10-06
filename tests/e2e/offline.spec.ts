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

  test("页面隐藏时间与语义事件补传联合验收", () => {
    test.skip(
      true,
      "内存演示模式不生成学习事件；独立 PostgreSQL 用例核对离线队列与补传。"
      + "页面隐藏时长和 Observer 有效停顿规则仍须在可复现隐藏状态的环境单独验收。",
    );
  });
});
