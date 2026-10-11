import { expect, test, type Page } from "@playwright/test";

async function registerSyntheticAccount(page: Page, email: string) {
  await page.goto("/register");
  await page.getByLabel("邮箱", { exact: true }).fill(email);
  await page.getByLabel("密码", { exact: true }).fill("SyntheticReadinessPass123");
  const submit = async () => {
    const response = page.waitForResponse((item) =>
      item.url().endsWith("/api/v1/auth/register") && item.request().method() === "POST");
    await page.getByRole("button", { name: "创建账号并进入" }).click();
    return response;
  };
  let response = await submit();
  if (response.status() === 429) {
    const seconds = Number(response.headers()["retry-after"]);
    expect(Number.isInteger(seconds) && seconds > 0 && seconds <= 60).toBe(true);
    // The combined suite has more registrations than one ingress window allows.
    await page.waitForTimeout(seconds * 1000);
    response = await submit();
  }
  expect(response.ok()).toBe(true);
  await expect(page).toHaveURL(/\/learn$/);
}

test("completed K-Means playback permits matching Tutor confirmation", async ({ page }) => {
  test.skip(process.env.PERSISTENCE_MODE !== "postgres" || process.env.CONTENT_SYNTHETIC_PREVIEW !== "1",
    "Requires an explicitly enabled local synthetic teaching release");
  test.setTimeout(120_000);
  await registerSyntheticAccount(page, `playback-${Date.now()}@example.invalid`);
  await page.getByRole("button", { name: "开始新实验" }).click();
  await page.getByRole("button", { name: "初始化新实验", exact: true }).click();
  await expect(page.locator(".lab-badge")).toContainText("实验版本 1");
  await page.getByRole("button", { name: "运行至结束" }).click();
  await expect(page.locator(".lab-badge")).toContainText("实验版本 2");
  const timeline = page.getByRole("slider", { name: /时间轴/ });
  const lastFrame = await timeline.getAttribute("max");
  expect(lastFrame).toBeTruthy();
  // Let playback finish naturally; changing the slider would mask the stale flag.
  await expect(timeline).toHaveValue(lastFrame!);
  await expect(page.getByRole("button", { name: "播放帧", exact: true })).toBeVisible();
  const tutor = page.getByRole("complementary", { name: "AI Tutor" });
  await tutor.getByLabel("围绕当前实验提问").fill("请增加 k");
  await tutor.getByRole("button", { name: "发送问题" }).click();
  const confirmation = tutor.getByRole("button", { name: "确认到参数草稿" });
  await expect(confirmation).toBeVisible();
  const accepted = page.waitForResponse((response) =>
    /\/teaching-actions\/[^/]+\/confirm$/.test(response.url()));
  await confirmation.click();
  expect((await accepted).status()).toBe(200);
  await expect(tutor.getByText("已确认", { exact: true })).toBeVisible();
});

test("Tutor visible-frame questions and persistent paired practice with server-enforced assessment", async ({ page }, testInfo) => {
  test.skip(process.env.PERSISTENCE_MODE !== "postgres" || process.env.CONTENT_SYNTHETIC_PREVIEW !== "1",
    "Requires an explicitly enabled local synthetic teaching release");
  test.setTimeout(180_000);
  const email = `readiness-${Date.now()}@example.invalid`;
  await registerSyntheticAccount(page, email);
  await page.getByRole("button", { name: "开始新实验" }).click();
  await expect(page).toHaveURL(/\/lab\/[0-9a-f-]+$/);
  await page.getByRole("button", { name: "初始化新实验", exact: true }).click();
  await expect(page.locator(".lab-badge")).toContainText("实验版本 1");
  const tutor = page.getByRole("complementary", { name: "AI Tutor" });
  await tutor.getByLabel("围绕当前实验提问").fill("当前阶段是什么？");
  await tutor.getByRole("button", { name: "发送问题" }).click();
  await expect(tutor).toContainText("initialized");
  await page.getByRole("button", { name: "运行至结束" }).click();
  await expect(page.locator(".lab-badge")).toContainText("实验版本 2");
  await page.getByRole("slider", { name: /时间轴/ }).fill("0");
  const turnRequest = page.waitForRequest((request) => request.url().endsWith("/tutor/turns") && request.method() === "POST");
  await tutor.getByLabel("围绕当前实验提问").fill("回退后的当前阶段是什么？");
  await tutor.getByRole("button", { name: "发送问题" }).click();
  expect((await turnRequest).postDataJSON().frameId).toBeTruthy();
  await expect(tutor.getByText(/当前阶段是 initialized/).last()).toBeVisible();
  const timeline = page.getByRole("slider", { name: /时间轴/ });
  const latestIndex = await timeline.getAttribute("max");
  expect(latestIndex).toBeTruthy();
  await timeline.fill(latestIndex!);
  await tutor.getByLabel("围绕当前实验提问").fill("请增加 k");
  await tutor.getByRole("button", { name: "发送问题" }).click();
  const confirmation = tutor.getByRole("button", { name: "确认到参数草稿" });
  await expect(confirmation).toBeVisible();
  let confirmationRequests = 0;
  page.on("request", (request) => {
    if (/\/teaching-actions\/[^/]+\/confirm$/.test(request.url())) confirmationRequests++;
  });
  await page.getByRole("slider", { name: /时间轴/ }).fill("1");
  await confirmation.click();
  await expect(tutor.getByRole("alert")).toContainText("这条建议来自另一实验");
  expect(confirmationRequests).toBe(0);
  await expect(confirmation).toBeVisible();
  await timeline.fill(latestIndex!);
  const accepted = page.waitForResponse((response) =>
    /\/teaching-actions\/[^/]+\/confirm$/.test(response.url()));
  await confirmation.click();
  expect((await accepted).status()).toBe(200);
  expect(confirmationRequests).toBe(1);
  await expect(tutor.getByText("已确认", { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("tutor-ready.png"), fullPage: true });

  await page.goto("/challenges");
  await expect(page.getByText(/合成审核演练/)).toBeVisible();
  await page.getByLabel("运行前的预测").selectOption("no");
  await page.getByRole("button", { name: "保存预测并进入任务" }).click();
  await page.getByRole("button", { name: "运行两侧实验" }).click();
  await expect(page.getByRole("region", { name: "左侧对照实验" })).toContainText("kmeans");
  await page.getByLabel("观察后的结论").selectOption("no");
  await page.getByLabel("你的解释").fill("两侧固定同一数据与 K，只改变初始化，收敛后的 SSE 不同。");
  await page.getByRole("button", { name: "提交解释与证据" }).click();
  await expect(page.getByRole("region", { name: "核验结果" })).toContainText("程序核验已保存");
  const completedURL = page.url();
  await page.reload();
  await expect(page.getByRole("region", { name: "核验结果" })).toBeVisible();
  await expect(page).toHaveURL(completedURL);

  await page.goto("/challenges");
  await page.getByLabel("选择对照任务").selectOption("1");
  await page.getByLabel("任务模式").selectOption("assessment");
  await page.getByLabel("运行前的预测").selectOption("no");
  // Lose the response after the server saved the assessment; its UUID never reaches the UI.
  await page.route("**/api/v1/challenges/attempts", async (route) => {
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    await route.abort();
  }, { times: 1 });
  await page.getByRole("button", { name: "保存预测并进入任务" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.reload();
  await page.getByRole("link", { name: "继续未完成测评" }).click();
  await expect(page.getByRole("status")).toContainText("服务端已关闭此账号的 Tutor");
  await page.getByRole("button", { name: "运行两侧实验" }).click();
  await page.getByLabel("观察后的结论").selectOption("no");
  await page.getByLabel("你的解释").fill("本次不同矩形的数据仍提供两个不同的局部终止结果。");
  await page.getByRole("button", { name: "提交解释与证据" }).click();
  await expect(page.getByRole("region", { name: "核验结果" })).toContainText("transfer: 1");
  await page.screenshot({ path: testInfo.outputPath("challenge-complete.png"), fullPage: true });
  await page.goto("/challenges");
  await page.getByLabel("选择对照任务").selectOption("0");
  await page.getByLabel("任务模式").selectOption("assessment");
  await page.getByLabel("运行前的预测").selectOption("no");
  await page.getByRole("button", { name: "保存预测并进入任务" }).click();
  await page.getByRole("button", { name: "运行两侧实验" }).click();
  await page.getByLabel("观察后的结论").selectOption("no");
  await page.getByLabel("你的解释").fill("本题已在练习中完成，本次重新观察相同的完成帧。");
  await page.getByRole("button", { name: "提交解释与证据" }).click();
  const review = page.getByRole("region", { name: "核验结果" });
  await expect(review).toContainText("practice: 1");
  await expect(review).toContainText("本次记录为无辅助复习，不计为新案例迁移");
  await page.goto("/learn");
  await expect(page.getByText(/规则估计/).last()).toBeVisible();
});
