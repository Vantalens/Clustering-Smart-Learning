import { expect, test } from "@playwright/test";

// TEST-006 前端部分：两客户端共享同一服务端实验，
// A 推进版本后，B 用旧快照提交必须收到 409 并给出恢复选择。
test("双客户端版本冲突：旧版本提交触发 409 并提供恢复选择", async ({ browser }) => {
  const contextA = await browser.newContext();
  const pageA = await contextA.newPage();
  await pageA.goto("/lab/demo");
  await expect(pageA.getByText("正在恢复会话与实验快照")).toBeHidden();
  await pageA.getByRole("button", { name: "初始化新实验" }).click();
  const badgeA = pageA.locator(".lab-badge");
  await expect(badgeA).toContainText("实验版本");
  const versionBefore = await badgeA.innerText();
  const experimentId = await pageA.evaluate(() => localStorage.getItem("kmeans-experiment:demo"));
  expect(experimentId).toBeTruthy();

  const contextB = await browser.newContext();
  await contextB.addInitScript((id: string) => {
    localStorage.setItem("kmeans-experiment:demo", id);
  }, experimentId);
  const pageB = await contextB.newPage();
  await pageB.goto("/lab/demo");
  await expect(pageB.getByText("正在恢复会话与实验快照")).toBeHidden();
  await expect(pageB.locator(".lab-badge")).toHaveText(versionBefore);

  await pageA.getByRole("button", { name: "单步执行" }).click();
  await expect(badgeA).not.toHaveText(versionBefore);

  await pageB.getByRole("button", { name: "单步执行" }).click();
  await expect(pageB.getByText("实验已在其他位置更新")).toBeVisible();
  await expect(pageB.getByRole("button", { name: "载入最新状态" })).toBeVisible();
  await expect(pageB.getByRole("button", { name: "保留草稿" })).toBeVisible();

  await pageB.getByRole("button", { name: "载入最新状态" }).click();
  await expect(pageB.locator(".lab-badge")).toHaveText(await badgeA.innerText());

  await contextB.close();
  await contextA.close();
});
