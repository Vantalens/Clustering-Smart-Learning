import { expect, test, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

type ReplayItem = { kind: string; eventId?: string; sequence?: number };

async function replay(page: Page, sessionId: string): Promise<ReplayItem[]> {
  return page.evaluate(async (id) => {
    const response = await fetch(`http://127.0.0.1:8000/api/v1/sessions/${id}/replay?limit=100`, {
      credentials: "include",
    });
    if (!response.ok) throw new Error(`Replay request failed: ${response.status}`);
    const body: { items: ReplayItem[] } = await response.json();
    return body.items;
  }, sessionId);
}

test("持久化账号离线语义事件补传、回放去重与隔离浏览器上下文恢复", async ({ browser }) => {
  test.setTimeout(120_000);
  const email = `browser-${randomUUID()}@example.invalid`;
  const password = "SyntheticE2ePass2026!";
  const firstContext = await browser.newContext();
  const secondContext = await browser.newContext();
  try {
    const first = await firstContext.newPage();
    await first.goto("/register");
    await first.getByLabel("邮箱").fill(email);
    await first.getByLabel("密码").fill(password);
    await first.getByRole("button", { name: "创建账号并进入" }).click();
    await expect(first.getByRole("heading", { name: "继续探索聚类" })).toBeVisible();

    await first.getByRole("button", { name: "开始新实验" }).click();
    await expect(first).toHaveURL(/\/lab\/[0-9a-f-]{36}$/);
    const sessionId = new URL(first.url()).pathname.split("/").at(-1)!;
    await expect(first.getByText("正在恢复会话与实验快照")).toBeHidden();
    await first.getByRole("button", { name: "初始化新实验" }).click();
    await expect(first.locator(".lab-badge")).toContainText("实验版本 1");
    await expect.poll(async () => (await replay(first, sessionId)).filter((item) => item.kind === "event").length, {
      timeout: 15_000,
    })
      .toBe(1);
    await expect(first.getByRole("status").filter({ hasText: "学习事件待同步" }))
      .toContainText("0 条");

    await firstContext.setOffline(true);
    await first.getByText("查看当前帧指标").click();
    await expect(first.getByRole("status").filter({ hasText: "学习事件待同步" }))
      .toContainText("1 条");
    const queued = await first.evaluate((id) => {
      const key = Object.keys(localStorage).find((item) => item.startsWith("csl-events:v1:") && item.endsWith(`:${id}`));
      if (!key) throw new Error("Learning event queue was not stored");
      const value = JSON.parse(localStorage.getItem(key)!);
      return value.events as { eventId: string; eventType: string; sequence: number }[];
    }, sessionId);
    expect(queued).toHaveLength(1);
    expect(queued[0]).toMatchObject({ eventType: "metric.viewed", sequence: 2 });

    await firstContext.setOffline(false);
    await expect(first.getByRole("status").filter({ hasText: "学习事件待同步" }))
      .toContainText("0 条", { timeout: 15_000 });
    await expect.poll(async () =>
      (await replay(first, sessionId)).filter((item) => item.eventId === queued[0].eventId).length,
    ).toBe(1);
    const repeated = await first.evaluate(async ({ id, event }) => {
      const csrf = document.cookie.split("; ").find((part) => part.startsWith("csl_csrf="));
      if (!csrf) throw new Error("CSRF cookie was not available to the page");
      const response = await fetch(`http://127.0.0.1:8000/api/v1/sessions/${id}/events/batch`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": decodeURIComponent(csrf.slice(9)) },
        body: JSON.stringify({ events: [event] }),
      });
      return { status: response.status, body: await response.json() as { ackedEventIds: string[] } };
    }, { id: sessionId, event: queued[0] });
    expect(repeated.status).toBe(200);
    expect(repeated.body.ackedEventIds).toContain(queued[0].eventId);
    await expect.poll(async () =>
      (await replay(first, sessionId)).filter((item) => item.eventId === queued[0].eventId).length,
    ).toBe(1);

    const second = await secondContext.newPage();
    await second.goto("/login");
    await second.getByLabel("邮箱").fill(email);
    await second.getByLabel("密码").fill(password);
    await second.getByRole("button", { name: "登录", exact: true }).click();
    await expect(second.getByRole("heading", { name: "继续探索聚类" })).toBeVisible();
    await second.getByRole("link", { name: "继续实验" }).click();
    await expect(second).toHaveURL(new RegExp(`/lab/${sessionId}$`));
    await expect(second.locator(".lab-badge")).toContainText("实验版本 1");
    expect((await replay(second, sessionId)).filter((item) => item.eventId === queued[0].eventId))
      .toHaveLength(1);
  } finally {
    await secondContext.close();
    await firstContext.close();
  }
});

test("TEST-013 Tutor 仅对当前实验中的点执行自动高亮", async ({ page }) => {
  test.setTimeout(120_000);
  await page.goto("/register");
  await page.getByLabel("邮箱").fill(`highlight-${randomUUID()}@example.invalid`);
  await page.getByLabel("密码").fill("SyntheticE2ePass2026!");
  await page.getByRole("button", { name: "创建账号并进入" }).click();
  await expect(page.getByRole("heading", { name: "继续探索聚类" })).toBeVisible();
  await page.getByRole("button", { name: "开始新实验" }).click();
  await expect(page.getByText("正在恢复会话与实验快照")).toBeHidden();
  await page.getByRole("button", { name: "初始化新实验" }).click();
  await expect(page.locator(".lab-badge")).toContainText("实验版本 1");

  const question = page.getByLabel("围绕当前实验提问");
  const send = page.getByRole("button", { name: "发送问题" });
  await question.fill("请高亮点 p1。");
  await expect(send).toBeEnabled();
  await send.click();
  await expect(page.getByText("高亮目标：点 p1（仅当前实验版本）。")).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "已在画布标示点 p1。" })).toBeVisible();
  await expect(page.locator('[aria-label="二维聚类实验画布"] circle[aria-label^="点 p1，"]'))
    .toHaveAttribute("aria-pressed", "true");

  await question.fill("请高亮不存在的点 p999。");
  await expect(send).toBeEnabled();
  await send.click();
  await expect(page.getByText("当前实验无法核验你指定的点，因此不能创建高亮动作。"))
    .toBeVisible();
  await expect(page.getByText("高亮目标：点 p1（仅当前实验版本）。")).toHaveCount(1);
  await expect(page.getByText("高亮目标：点 p999（仅当前实验版本）。")).toHaveCount(0);
});
