# S6 TASK-031：学习证据、掌握投影与复习安排

日期：2026-10-04，CI 证据更新于 2026-10-05。状态：开发者本地合成验证与 PR CI 已完成；非作者评审、PostgreSQL 候选验收和教育审核未完成。本报告更新了 [S5 合并前快照](../S5/GITHUB_PROGRESS_AND_WORKPACKAGES_2026-10-04.md)，不改写该历史记录。

## 当前项目进度

| 范围 | 已有证据 | 仍需验证 |
|---|---|---|
| 集成基线 | [PR #13](https://github.com/Vantalens/Clustering-Smart-Learning/pull/13) 已由 Owner 于 2026-10-04 合入 `main`，合并 SHA `1461a49e8d83e71fefe6b7315be780dd9ae83370`；[合并后 main CI](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37200500694) 成功 | 宽范围 PR 的非作者分模块评审、Next 专用 lint 规则减少后的覆盖复核 |
| 账号、实验、六算法、Tutor Stub、观察和研究 | PR #13 的 API/Web/文档/密钥扫描 CI 均通过；SQLite 与内存合成路径已有本地证据 | PostgreSQL 迁移和并发、浏览器跨设备和离线 E2E、教学审核、真实供应商和研究审批 |
| 本次学习闭环 | 0005 添加四张学习表；API-005/006；九节点目录、版本化掌握规则及学习首页；本地 API 121 项、Web 30 项通过 | 已审核评估来源、真实挑战/无辅助测评、PG 并发与备份恢复、教学阈值、非作者复核 |

按完整需求验收而非代码存在与否计，15 项 REQ 当前为 **0 done、13 in_progress、2 todo**。本次 REQ-009 从 todo 进入 in_progress；REQ-010 和 REQ-013 仍为 todo。测试数和 CI 成功只覆盖已实现代码，不等于全产品验收或真人教学效果。

## 本次交付与影响面

- 文档先行：ADR-012 定义证据来源、`mastery-v1` 规则、失效重算、复习时间、迁移边界；后端结构文档同步 API-005/006，追踪矩阵同步 REQ-002/009。
- 数据：迁移 `20261004_0005` 只新增 `learning_evidence`、`learner_states`、`mastery_records`、`review_schedules` 及约束/索引。升级后旧 API 可继续访问原表；新版持久化服务启动要求 0005。真实有数据回滚应走备份/应用回退，不能直接用测试用 downgrade。
- 数据审查补充：`review_schedules` 通过 `(mastery_record_id, user_id, node_id)` 复合外键绑定本人同知识点的掌握记录；单独的两个外键无法阻止跨用户/跨知识点错挂。迁移和模型同步此约束，并用开启外键检查的合成库验证拒绝路径。
- 服务：内部 `VerifiedEvidence` 输入经规则校验后，在用户行锁保护的事务中写证据、状态、不可变前后记录和复习项。无两类、两来源且至少一条无辅助等条件时继续返回 `mastery: null`；同一来源重试幂等，不同内容 409；失效后重算。没有开放客户端自报分数的写接口。
- 前端：公共 Python/TypeScript 契约使用同一个金样例；学习页从本人只读接口展示规则区间及待复习项。请求失败显示“暂时不可用”，不会误报“没有记录”；挑战内容待审核，暂不提供虚假完成按钮。
- 静态影响面：`rg -n "LearningService|record_verified_evidence|learning_map|getLearningMap|getReviews|review_schedules|learning_evidence" apps packages/contracts/src -g '!node_modules' -g '!*.lock'` 覆盖路由→服务→表、前端客户端→学习页、迁移和测试。没有改实验算法、Tutor Provider 或研究导出路径。

## 验证与审核边界

在独立工作树的锁定依赖环境运行：

```text
.venv\Scripts\python.exe -m pytest apps/api/tests -q --cov=apps/api/app --cov-report=term --cov-fail-under=80 --basetemp=.pytest_task031 -p no:cacheprovider
.venv\Scripts\ruff.exe check apps/api scripts workers
.venv\Scripts\python.exe scripts/validate_docs.py
apps\web\node_modules\.bin\tsc.CMD --noEmit --project apps/web/tsconfig.json
apps\web\node_modules\.bin\vitest.CMD run --config apps/web/vitest.config.ts
```

在 `apps/web` 工作目录运行 `node_modules\.bin\eslint.CMD .` 和 `node_modules\.bin\next.CMD build`。

本地合成结果：API 121 项通过、整体覆盖率 91.89%；Web 30 项通过；Ruff、ESLint、TypeScript、文档编号和生产构建通过。空 SQLite 探针库执行 0005 upgrade→0004 downgrade→0005 reupgrade，升级后均通过 `alembic.check`。测试涵盖新用户空状态、本人隔离、证据不足、多类别来源、辅助上限、幂等与 409、失效审计、事务失败回滚、游标和 401；新增开启 SQLite 外键检查后的跨所有者/跨知识点错挂拒绝测试。未在真实 PostgreSQL 或浏览器中复现。此处数字属于开发者本地证据；以当前分支最终 CI 为准。

[PR #20](https://github.com/Vantalens/Clustering-Smart-Learning/pull/20) 的 [CI 运行 37277557045](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37277557045) 中 `api`、`web`、`docs`、`secret-scan` 四项全部通过。该工作流没有 PostgreSQL 任务，也未执行浏览器 E2E；本报告补充后的最终提交仍须复查 CI。

## 后续短期任务与建议责任

以下为交付建议，实际开发者不受历史分工限制；非作者复核、教学审核及 Owner 合并责任必须保留。每包从最新 `main` 建一个 `agent/<任务>` 短期分支，独立 PR 同步契约、测试和追踪。

| 顺序 | 任务包及对应需求 | 建议执行 / 验收 | 下一交付与完成证据 |
|---|---|---|---|
| 1 | TASK-031 收口；REQ-002/009 | 李子正或可用开发者；刘可欣审规则，卢欣悦验收 | 本 PR CI、非作者代码审核；在可用 PG 环境核查 0005 与并发、备份恢复；经审核的程序评分来源接入前仍保持内部写入边界。 |
| 2 | TASK-042/043/046；REQ-014/015 | 刘可欣或可用开发者；指导教师审内容，李子正审程序契约 | MC-01～12 的 24 个固定对照案例、双侧快照与程序真值；审核前标记 `pending_review`。 |
| 3 | TASK-021/024/025；REQ-006/007/014 | 李子正或可用开发者；刘可欣审教学，尧望审权限 | 50 条版本化 Tutor Harness、证据不足降级、引用/动作校验和成本边界；千帆真实适配仍在开关后。 |
| 4 | TASK-033/034/047；REQ-010/015 | 胡育诚、刘可欣或可用开发者；卢欣悦验收，指导教师审量表 | 已审核挑战的预测→运行→解释→迁移、确定性评分与证据写入；Tutor 关闭的无辅助测评及 TEST-017/030。依赖任务包 2 与 1 的审核结果。 |
| 5 | TASK-037/038；REQ-001/003/005/008/012 | 尧望协调，前后端开发者执行；卢欣悦主验 | PG 事务/迁移/备份恢复、真实浏览器双端及离线 E2E、500 点性能、Worker 调度、安全隐私和故障注入。先核实可用 PG/Docker 环境。 |
| 6 | TASK-035/036/041/048；REQ-011/013/015 | 卢欣悦协调；李子正审数据，尧望审审批 | 删除执行与审计、合成导出双人核对、2027 正式通知与容量表。保存期限和审批明确前真实导出继续关闭。 |
| 7 | TASK-039/048；全部 REQ | 卢欣悦主验、尧望集成，模块非作者复核 | 31 项计划测试、核心 E2E、REV-001/002、TEST-022、缺陷/风险和同 SHA 证据齐备后，再决定 RC Tag。 |

## 风险与门禁结论

本机 Docker 守护进程未运行，且没有可用的 PostgreSQL 服务，因此 0005 只在合成空 SQLite 演练。真实数据迁移、降级、备份恢复须另行审批和记录。规则阈值与九节点目录尚未由教育 Reviewer 确认，课程挑战与真实评分来源尚未接入；现有“规则估计”不得用于学习效果宣称。浏览器视觉、跨设备、独立作者复现与 REV-001/002、TEST-022 均无签署。**本次处于开发评审阶段，不满足发布候选门禁。**

## 2026-10-05 评审修复待 CI 复核

PR 审核指出：失效后若剩余一条有效证据但不足以产生掌握区间，不可变 `MasteryRecord` 曾把有效证据 ID 记为空。现在审计记录始终保留重算时仍有效的证据 ID；公开学习地图在证据不足时仍显示未评估。定向学习服务测试 7 项、Ruff 与差异检查通过，并新增“失效后保留另一条有效证据 ID”的断言。PostgreSQL 0005、带数据恢复和教育规则审核仍以独立门禁为准。
