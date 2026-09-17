# TASK-004 公共 Schema 与契约测试记录

日期：2026-09-17
状态：`in_review`（本地实现、审核和原子提交完成，尚未 push 或创建 PR）
源分支：`agent/task-004-public-schema`
目标分支：`main`
基线提交：`83ede24223a464920a416ebffa9fb3dd5bc23562`

## 1. 任务冻结

- 关联需求：REQ-003、REQ-005、REQ-006、REQ-007。
- 关联测试：TEST-005、TEST-010、TEST-013 的契约测试骨架；不声明这些端到端测试已完成。
- 项目类型：Web 全栈，并适用 AI/Agent 工具附加检查。
- 主模块：`packages/contracts`；后端镜像模型位于 `apps/api/app/contracts`。
- RACI：尧望负责并审批范围；当前 AI 会话执行；胡育诚、李子正负责后续前后端评审；刘可欣知会算法帧边界。
- 输入：平台架构中的 `ExperimentState`、`LearningEvent`、`TeachingAction` 和 Tutor SSE 设计。
- 输出：实验公共类型、语义事件、Tutor 流事件、教学动作、共享金样例和双端测试。
- 不在范围：K-Means 数值计算、实验 API、数据库、外部模型、动作执行、持久化与跨设备恢复。
- 可用能力：未发现需要调用的专用 Codex skill 或插件；使用现有 Pydantic、TypeScript、Vitest 和 Pytest，不新增依赖。

## 2. 影响面与边界

实际检查：

```powershell
rg -n "contracts|ExperimentSnapshotExport|HealthResponse" apps packages .github
rg -n "TASK-004|LearningEvent|TeachingAction|ExperimentState" docs
```

结论：变更前 Python 契约只被 API 入口导入，TypeScript 契约只被 Web 健康组件导入；无数据库、算法运行时或 Worker 调用。现有 `HealthResponse`、`ErrorResponse` 和健康接口保持原字段与导入路径。新公共 JSON 协议使用 camelCase、`schemaVersion: 1` 和禁止未知字段的策略。

## 3. 实现与公共接口

- Python 单文件契约拆分为按 common、experiments、events、actions、tutor 分域的包，并从包入口重导出现有健康类型。
- TypeScript 契约按相同领域拆分，由 `@clustering/contracts` 原入口统一导出。
- `ExperimentSnapshotExport` 升级为版本化快照；公共帧只保存定位、版本、配置和受控算法载荷，K-Means 专用载荷留给 TASK-006。
- `LearningEvent` 拒绝非 UTC 时间、非 JSON 数值和密码、令牌、逐键输入、未发送文本、截图或录音等禁止字段。
- `TeachingAction` 使用判别联合和权限矩阵；参数/场景建议必须确认，其他已批准展示动作可自动执行。
- Tutor 只定义 `text_delta`、`citation`、`teaching_action`、`usage`、`completed`、`failed` 六类流事件，不接入模型服务。
- Python 与 TypeScript 消费同一组有效/无效 JSON 金样例；无代码生成器、运行时 Schema 依赖或新增包。

## 4. 验证证据

| 检查 | 实际结果 |
|---|---|
| `uv run ruff check apps/api scripts workers` | 通过 |
| `uv run pytest --cov=apps/api/app --cov-report=term-missing --cov-fail-under=80` | 16 passed；整体覆盖率 95.47% |
| `uv run pytest apps/api/tests/test_public_contracts.py --cov=apps/api/app/contracts --cov-report=term-missing --cov-fail-under=85` | 14 passed；契约核心覆盖率 96.07% |
| `pnpm lint:web` | 通过 |
| `pnpm typecheck:web` | 通过 |
| `pnpm test:web` | 2 个测试文件、5 项测试通过 |
| `pnpm build:web` | 通过；现有四条路由构建成功 |
| `uv run python scripts/validate_docs.py` | 通过；REQ 15、FLOW 11、TASK 48、TEST 31 的定义与引用一致 |
| `git diff --check` | 通过；仅有 Windows 行尾转换提示 |

覆盖的失败样例包括未知版本、额外字段、非法 UUID、非 UTC 时间、禁止隐私字段、动作权限不匹配、未知流事件、非法引用 URL 以及 Python/JavaScript 非有限数值。

## 5. 代码审核

- 正确性：共享金样例在双端通过；快照与帧的实验、数据、预处理、算法和版本关系受校验。
- 健壮性与鲁棒性：拒绝未知字段、错误判别值、重复对象 ID、非有限数值和不一致快照。
- 安全与隐私：事件载荷递归拒绝高风险采集字段；教学动作受白名单和确认权限约束；未新增密钥或网络调用。
- 性能：守卫只遍历单个协议对象；数据集硬限制为 1–500 点，不引入额外 I/O。
- 可维护性：Python/TypeScript 按同一领域边界组织；去除 Tutor 子类字段覆盖和类型忽略。
- 可测试性：有效与无效样例共享，TypeScript 教学动作联合包含编译期穷尽检查。
- 用户体验：本任务不改变页面或用户流程；健康接口保持兼容。
- 阻断项：0。

非阻断 issue 草案：

1. `P3 / test / web / S1`：Vitest 提示未来 native config loader 不支持当前 CommonJS 加载方式；后续独立任务评估 `type: module` 或 `.mjs`，本任务不扩展配置范围。
2. `P3 / refactor / api / S1`：FastAPI TestClient 暴露 Starlette/httpx 与 anyio 弃用警告；等待上游兼容方案或依赖升级任务处理，不在本任务升级依赖。

## 6. 回滚与交付状态

回滚只需 revert 本任务的原子提交；无迁移、数据修复或外部服务回滚。当前没有 push、PR 或发布 Tag；本地提交 SHA 以 Git 历史为准，后续远端操作仍须由 Owner 另行确认。
