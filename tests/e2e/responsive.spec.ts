import { expect, test } from "@playwright/test";

// 前端设计规范 <768px 断点：单列布局、无横向溢出、核心控件可达。
test.describe("窄屏响应式（375px）", () => {
  test.use({ viewport: { width: 375, height: 812 } });

  test("工作台单列布局无横向溢出且核心控件可见", async ({ page }) => {
    await page.goto("/lab/demo");
    await expect(page.getByText("正在恢复会话与实验快照")).toBeHidden();

    const horizontalOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(horizontalOverflow).toBeLessThanOrEqual(0);

    await expect(page.locator("#algorithm-select")).toBeVisible();
    await expect(page.locator('[aria-label="二维聚类实验画布"]')).toBeVisible();
    await expect(page.getByRole("button", { name: "初始化新实验" })).toBeVisible();
    await expect(page.getByText(/当前草稿 \d+\/500 点/)).toBeVisible();
  });
});
