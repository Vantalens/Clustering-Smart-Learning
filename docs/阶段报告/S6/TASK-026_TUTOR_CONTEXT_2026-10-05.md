# TASK-026：Tutor 多轮追问的冻结上下文与版本隔离

状态：PR #14 `cfddd61` 的七项 CI 通过；新一轮评审修复本地通过、待提交与新 CI；独立教育审核未完成。日期：2026-10-08。
基线：`origin/main` `1461a49`；关联 REQ-006、TEST-010/011、TASK-026、ADR-009。

## 边界与影响面

`POST /tutor/turns` 和 SSE 的公共契约保持兼容。服务在创建回合时冻结同一用户、对话、实验的最近至多 3 个已完成回合 ID，生成时重验其所有者及状态。只提取受限主题标签和已存版本/帧元数据；历史学生原文、旧回答、跨实验或跨用户内容不得成为当前事实。当前帧的事实提取、审核片段过滤、动作白名单和非 Stub Provider 降级规则继续生效。旧锚点缺少上下文字段时走单轮路径，不需迁移。

调用关系：`TutorService.create_turn → tutor_turns`；`TutorService.stream_events → _compose_events → plan_facts / StubProvider / plan_action / validate_draft`。影响后端 Tutor 与其集成测试，不改 Web 公共类型、算法引擎和数据库结构。

## 验收与回退

- 同一对话连续追问可识别上一轮的受限主题；取用的历史 ID 与创建时一致，数量有界。
- 切换实验版本后只陈述历史版本和帧引用，当前精确数值仍来自新锚点；跨实验、跨用户、未完成回合不进入上下文。
- 重生成沿用原快照及上下文 ID；幂等重试不产生新回合。无已审核资料时不补造教学结论。
- 执行 Tutor 定向、全 API、Ruff、文档编号及 PR CI。独立教育审核与合成 Harness 50 例仍单列，不以词语命中替代教学质量。

回退为撤销本任务的代码提交；新增锚点键可由旧服务忽略，无 schema 变更。

## 开发者本地证据与剩余限制

- Tutor 定向用例 6 项通过，覆盖最近三个已完成回合、未完成回合排除、跨版本旧文本隔离、跨用户伪造历史 ID、旧锚点兼容、跨实验排除与重生成锚点不变。
- 最终差异的完整 API 回归 116 passed、92% 覆盖率；Ruff、文档编号和差异检查通过。回归输出含 38 条依赖弃用/SQLite 连接资源警告，本任务没有改动其来源。
- 初测暴露 SQLite `created_at` 同秒并列会打乱“上一轮”顺序；实现改按显式 `completed_at` 选取最近已完成回合，并重跑通过。
- 当前 `main` 的 Stub 仍是单帧事实模板；PR #14 的已审核短片段与引用修正尚未合并。因此本任务只增强连续追问的上下文定位和版本隔离，不宣称 50 条 Harness 的 5 条追问已通过，更不宣称达到 REQ-006 的 95% 实质回答或教学效果门禁。合并顺序需先由 Owner 审核 PR #14，随后复核两个 PR 对 Tutor 组合路径的影响。
- 本地 Docker daemon 未运行，未执行 PostgreSQL 真实库验证；待临时库 CI 合入后，为 Tutor 多轮查询和 JSONB 锚点补充真实库集成证据。

## 2026-10-07：PR #14 组合复核

将本任务七文件草稿在 PR #14 最新代码上隔离重放，保留其已审核短片段校验和拒答修复；`TutorService.validate_draft` 同时接收当前帧事实及片段。新增结构化合成历史夹具后，50 条 Harness 自动检查为 50/50；TH-043 的旧版本/帧 ID 与当前版本分别核验，五条追问不再附带未请求的 `show_metric`。有历史语境的越权拒答不加旧主题、不发引用或动作。Tutor/Harness 定向 12 项通过，API 全量 170 passed、4 skipped、覆盖率 93.39%；Ruff、文档编号与差异检查通过。上述是开发者本地合成证据；最终 PR CI、教育 Reviewer 和候选 PostgreSQL 路径仍独立验收。

临时 PostgreSQL CI 后续增加真实 `create_turn/stream_events` 的 JSONB 历史锚点检查；本机没有服务，因此这一项须由 PR 的 `postgres` 作业给出结果。带数据候选恢复和教学审核仍是独立门禁。

## 2026-10-07：PR 评审意见修复

PR #14 的旧拒答意见已由空事实/片段引用、`is_refusal` 校验及不产生教学动作的测试覆盖。本轮其余意见涉及等价越权表述、失败时的上下文降级、隔轮主题检索、自动动作漏检及 REQ-006 数字过期。Stub 现在识别“读取其他用户的会话”“修改掌握度”等同类请求；失败降级与正常 Stub 共用有界主题引导和事实校验，拒答不加历史引导。主题仅从冻结的至多三个已完成回合提取标签，旧原文和数值不进入当前帧事实。Harness 对声明的自动动作增加缺失检查，TH-040 改为跨两轮的合成追问；追踪矩阵记录组合后的 50/50，同时保留人工教育审核缺口。

本地 `uv run pytest --cov=apps/api/app --cov-report=term --cov-fail-under=80 -q -ra -p no:cacheprovider --basetemp .pytest_api` 为 **175 passed、4 skipped、覆盖率 93.41%**；`uv run python -m scripts.run_tutor_harness --fail-on-failures` 为 **50/50 自动通过**。Tutor/Harness 定向 17 passed，Ruff、文档编号及差异检查通过。跳过项为本机缺少一次性 PostgreSQL 服务的既有集成测试；PR #14 上一 SHA 的真实 PostgreSQL 与七项 CI 已通过，本轮提交后仍须重新通过 CI。人工教学量表、真实 Provider、非作者复核和候选门禁没有因此完成。

## 2026-10-08：高亮目标与掌握规则评审修复

PR #14 后续评审发现，`mastery + 更新` 的词共现会把“掌握度是如何更新的？”误判为直接改写请求；Stub 对任何“高亮点”请求一律拒绝，也挡住了当前实验中的 `p1`。本轮按 ADR-009 先收紧契约：把点 ID 冻结到本人 Turn 锚点，显式高亮仅接受一个可解析且存在的目标；旧锚点、未知或混合目标拒绝且不调用 Provider。有效目标由服务端发出 `highlight_points` 自动动作，Web 在当前 K-Means 快照中复核版本与点 ID 后标示画布。实验版本在 Turn 创建后变化时不发动作；直接改写掌握度仍拒绝，询问规则时只说明平台的确定性证据规则，不把对话当作掌握证据。新增 TEST-013 的持久化浏览器路径，待 CI 的 PostgreSQL 作业执行。

开发者本地：API **183 passed、4 skipped，覆盖率 93.38%**；Tutor/Harness 定向 **25 passed**，合成 Harness **50/50**。Web **31 passed**，lint、类型检查与生产构建通过；Playwright 发现新增的持久化 TEST-013 共 2 项，本机没有一次性 PostgreSQL 服务，浏览器路径须以新 CI 为准。Ruff、文档编号和差异检查通过。上述证据不代表人工教育审核、真实 Provider 或发布候选签署完成。
