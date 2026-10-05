import { expect, test } from "@playwright/test";

// 500 点边界（REQ-003 业务规则上限 + 性能预算验收目标）：
// 通过本地草稿预置 500 点，记录初始化与运行至结束的实测耗时作为证据。
const STRESS_POINTS = Array.from({ length: 500 }, (_, i) => ({
  id: `s${i + 1}`,
  x: (i * 37) % 100,
  y: (i * 53) % 100,
}));

test("500 点草稿：画布渲染、初始化与运行实测", async ({ browser }) => {
  const context = await browser.newContext();
  await context.addInitScript((points) => {
    localStorage.setItem(
      "kmeans-draft:v1:demo:demo",
      JSON.stringify({ points, k: 5, initialization: "kmeans++", seed: 42 }),
    );
  }, STRESS_POINTS);
  const page = await context.newPage();

  await page.goto("/lab/demo");
  await expect(page.getByText("正在恢复会话与实验快照")).toBeHidden();
  const canvas = page.locator('[aria-label="二维聚类实验画布"]');
  await expect(canvas.locator("circle")).toHaveCount(500, { timeout: 15_000 });
  await expect(page.getByText(/当前草稿 500\/500 点/)).toBeVisible();

  const t0 = Date.now();
  await page.getByRole("button", { name: "初始化新实验" }).click();
  await expect(page.locator(".lab-badge")).toContainText("实验版本", { timeout: 30_000 });
  const initMs = Date.now() - t0;

  const t1 = Date.now();
  await page.getByRole("button", { name: "运行至结束" }).click();
  await expect(page.getByText(/结束原因/)).toBeVisible({ timeout: 30_000 });
  const runMs = Date.now() - t1;

  await expect(page.locator("#frame-timeline")).toBeVisible();
  console.log(`[perf] 500-point init=${initMs}ms run=${runMs}ms`);
  expect(initMs).toBeLessThan(15_000);
  expect(runMs).toBeLessThan(15_000);
  await context.close();
});
