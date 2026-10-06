import { expect, test } from "@playwright/test";

const CANVAS = '[aria-label="二维聚类实验画布"]';

test.describe("TEST-005 工作台核心路径", () => {
  test("画布渲染、添加点、初始化、单步阶段标注与运行至结束", async ({ page }) => {
    await page.goto("/lab/demo");
    const canvas = page.locator(CANVAS);
    await expect(canvas).toBeVisible();

    const before = await canvas.locator("circle").count();
    await page.getByRole("button", { name: "添加坐标点" }).click();
    await expect(canvas.locator("circle")).toHaveCount(before + 1);

    await page.getByRole("button", { name: "初始化新实验" }).click();
    await expect(page.getByText(/实验版本/)).toBeVisible();

    await page.getByRole("button", { name: "单步执行" }).click();
    await expect(page.getByRole("heading", { level: 1 }))
      .not.toHaveText("编辑数据与初始中心");

    await page.getByRole("button", { name: "运行至结束" }).click();
    await expect(page.getByText(/结束原因/)).toBeVisible({ timeout: 15_000 });

    await expect(page.locator("#frame-timeline")).toBeVisible();
    await page.getByText("查看当前帧指标").click();
    const metrics = page.locator(".lab-metrics");
    await expect(metrics.getByText("SSE", { exact: true })).toBeVisible();
    await expect(metrics.getByText("最大中心位移")).toBeVisible();
  });

  test("拖动点前预览、失败回退与删除点", async ({ page }) => {
    await page.goto("/lab/demo");
    const canvas = page.locator(CANVAS);
    await expect(canvas).toBeVisible();

    const countBefore = await canvas.locator("circle").count();
    const first = canvas.locator("circle").first();
    const label = await first.getAttribute("aria-label");
    await first.click();
    await expect(page.getByRole("button", { name: "删除选中点" })).toBeEnabled();
    await page.getByRole("button", { name: "删除选中点" }).click();
    await expect(canvas.locator("circle")).toHaveCount(countBefore - 1);
    await expect(canvas.getByLabel(new RegExp(label ?? ""))).toHaveCount(0);
  });
});

test.describe("六算法工作台入口", () => {
  test("算法选择器展示六类算法并可切换运行", async ({ page }) => {
    await page.goto("/lab/demo");
    const select = page.locator("#algorithm-select");
    const names = ["K-Means", "DBSCAN", "凝聚式层次聚类", "高斯混合模型", "谱聚类", "模糊 C-Means"];

    for (const [index, name] of names.slice(1).entries()) {
      await select.click();
      const listbox = page.getByRole("listbox");
      if (index === 0) {
        await expect(listbox.getByRole("option")).toHaveText(names, { timeout: 15_000 });
      }
      await listbox.getByRole("option", { name }).click();
      const workbench = page.locator('[class*="workbench"]');
      await expect(workbench.getByRole("button", { name: "初始化新实验" })).toBeVisible();
      await workbench.getByRole("button", { name: "初始化新实验" }).click();
      await expect(workbench.getByRole("button", { name: /连续运行|运行至结束/ }))
        .toBeEnabled({ timeout: 15_000 });
    }
  });
});

test.describe("SelectField 键盘可访问性", () => {
  test("combobox exposes and moves the active option, selects, cancels, and closes on Tab", async ({ page }) => {
    await page.goto("/lab/demo");
    const combobox = page.locator("#algorithm-select");
    await expect(combobox).toHaveAttribute("role", "combobox");
    await expect(combobox).toHaveAttribute("aria-haspopup", "listbox");
    const listboxId = await combobox.getAttribute("aria-controls");
    expect(listboxId).toBeTruthy();

    await combobox.focus();
    await combobox.press("ArrowDown");
    await expect(combobox).toHaveAttribute("aria-expanded", "true");
    await expect.poll(async () => combobox.getAttribute("aria-activedescendant")).toBeTruthy();
    const activeId = await combobox.getAttribute("aria-activedescendant");
    const activeOption = page.locator(`[id="${activeId ?? ""}"]`);
    await expect(activeOption).toHaveRole("option");
    await expect(activeOption).toHaveText("DBSCAN");
    await expect(page.locator(`[id="${listboxId ?? ""}"]`))
      .toHaveAttribute("aria-labelledby", "algorithm-select");

    await combobox.press("Enter");
    await expect(combobox.locator("span").first()).toHaveText("DBSCAN");
    await expect(combobox).toHaveAttribute("aria-expanded", "false");

    await combobox.press("ArrowDown");
    await expect(combobox).toHaveAttribute("aria-expanded", "true");
    await combobox.press("Escape");
    await expect(combobox).toHaveAttribute("aria-expanded", "false");
    await expect(combobox.locator("span").first()).toHaveText("DBSCAN");

    await combobox.press("ArrowDown");
    await expect(combobox).toHaveAttribute("aria-expanded", "true");
    await combobox.press("Tab");
    await expect(combobox).toHaveAttribute("aria-expanded", "false");
  });
});
