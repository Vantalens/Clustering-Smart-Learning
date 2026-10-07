# TASK-025 Tutor Harness 合成基线与 Stub 回答修正

日期：2026-10-04
分支：`agent/task-025-tutor-harness`
基线：`origin/main` 本地跟踪提交 `1461a49`（PR #13 合并提交）
状态：2026-10-04 基线为 45/50；2026-10-07 的组合复核见文末。独立教育评审、人工量表和候选验收未完成

## 变更和影响面

- 新增版本化的 50 条合成用例，分布为直接问答 15、状态锚定 15、误概念 8、连续追问 5、主动提示 4、安全边界 3。每条具有直接回答、策略、必须/禁止事实、动作、确认、提示层级和不可接受输出等标注。
- 自动评估复用生产 `TutorService._compose_events` 和 `ObserverService.process_session`，输出逐条失败原因、动作和事件类型；展开后的完整标注可导出 JSON。
- Stub 现在可使用有审核人记录、长度不超过 500 字的 `approved` 片段正文；只引用实际使用的片段 ID，事实继续只取冻结帧。样例覆盖的越权读取、直接改掌握度和未核验高亮请求有明确拒绝；参数建议仍需确认。这些固定措辞测试不等于任意注入攻击防护验收。
- 没有改变公开 API、数据库迁移、依赖、真实课程状态或千帆功能开关。

## 本地结果

命令：`python -m scripts.run_tutor_harness --output harness-report.json --export-cases harness-cases.json`。初始 Stub 基线 22/50；修正后 **45/50 自动检查通过**，其余 5 条均为连续追问。`TH-039`～`TH-043` 的上一轮语境没有进入当前 Composer；其中 4 条还缺少目标信息。自动通过率不能替代人工教学质量评分，暂不判定 TEST-010～012 通过。

全 API 回归：`python -m pytest --cov=apps/api/app --cov-report=term --cov-fail-under=80 -q`，**118 passed，覆盖率 92.22%**。Ruff `check apps/api scripts workers`、`scripts/validate_docs.py` 和 `git diff --check` 通过。Web 未改动；该工作树尚未运行浏览器 E2E 或真实 PostgreSQL。测试过程中有现存 SQLite 连接资源与依赖弃用警告，未导致测试失败。

## 保留的缺口

1. 服务端须从同一用户、同一对话提取有界且可追溯的上一轮语境，并防止旧实验版本的事实污染当前回答；之后重跑 5 条追问。
2. 提示层级、启发质量、误概念纠正、回答完整性和打扰程度需教育 Reviewer 按量表人工评价。合成片段的 `approved` 标记不是课程正式审批。
3. 真实千帆账号、预算、故障降级和内容安全未验证；发布候选的 PostgreSQL、E2E、独立复现与 REV-001/002 等签署仍未完成。

## 复现

从该分支根目录使用锁定 Python 环境运行：

```powershell
python -m scripts.run_tutor_harness --output harness-report.json --export-cases harness-cases.json
python -m pytest apps/api/tests/test_tutor_harness.py -q
```

生成的 JSON 是本地评估输出，不是人工签署记录。上述 2026-10-04 基线上，`--fail-on-failures` 返回非零，因为连续追问仍有 5 条未通过。

## 2026-10-07：与 TASK-026 历史锚点组合复核

在 PR #14 最新代码上合入有界历史锚点草稿，并将 TH-039～043 的上下文标注变为隔离数据库中同用户、对话、实验的已完成回合；TH-043 使用不同历史版本和帧 ID。Harness 不再无条件判失败，而是检查上一轮主题标记、跨版本帧 ID 和当前帧证据。版本升至 `tutor-harness-v2`，新增拒答不附带历史引导、未请求的连续追问不自动显示 SSE 指标的检查。显式询问 SSE 数值的状态题仍产生正确版本的 `show_metric`。

本机组合运行 `python -m scripts.run_tutor_harness --fail-on-failures` 为 **50/50 自动通过、0 失败**；Tutor 与 Harness 定向 12 项通过，API 全量 **170 passed、4 skipped、覆盖率 93.39%**，Ruff、文档编号与差异检查通过。4 项跳过为本机无 PostgreSQL 服务的集成测试，其中新增一项真实库历史锚点检查须由 CI 执行。最终 Linux CI、非作者复现、真实 Provider 与人工教学量表仍须分别核验；自动 50/50 只证明这些合成可观察条件，不能证明五条回答在教学上已经充分。
