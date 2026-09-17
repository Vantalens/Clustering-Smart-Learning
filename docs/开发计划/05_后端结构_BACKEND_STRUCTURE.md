# 聚类智学——认知驱动的聚类算法智能教学与可视化实验平台后端结构规范

版本：v0.2.0
状态：待评审
适用年度：2027 年度四川大学大学生创新训练计划
Owner：李子正
Reviewer：尧望

## 目录

- [1 结构目标](#1-结构目标)
- [2 模块与依赖方向](#2-模块与依赖方向)
- [3 核心实体](#3-核心实体)
- [4 API 契约](#4-api-契约)
- [5 事务 并发与任务](#5-事务-并发与任务)
- [6 安全 隐私与可观测性](#6-安全-隐私与可观测性)
- [7 迁移与测试](#7-迁移与测试)

## 1. 结构目标

后端使用 FastAPI 模块化单体和独立 Observer Worker。它负责身份、算法事实、版本化实验、事件持久化、Tutor Harness、学习证据和审计；不把供应商响应、数据库模型或未验证模型动作直接暴露给前端。

定位说明：本文是目标后端结构和后续任务契约。S0 当前只实现 FastAPI 健康入口、统一错误响应预留、内存模式就绪状态和 Worker 禁用入口，本文列出的数据库、身份、事件、Tutor 和审计模块尚未实现。

## 2. 模块与依赖方向

| 模块 | 责任 | 允许依赖 |
|---|---|---|
| `auth` | 注册、登录、刷新、注销、所有权 | shared、persistence |
| `learning` | 知识地图、掌握投影、复习安排 | content、evidence、persistence |
| `experiments` | 六类算法命令、算法专用帧/快照和版本 | algorithm、sessions、persistence |
| `algorithm` | 六类算法确定性计算、能力描述与事实查询 | 纯领域类型，不依赖 Tutor 或 Web |
| `sessions` | 学习会话、实验事件、回放 | persistence、contracts |
| `events` | 行为事件批收、去重和任务入队 | sessions、persistence |
| `observer` | 状态投影、特征和候选困难 | events、policy、persistence |
| `tutor` | 上下文、检索、规划、校验、生成和降级 | algorithm 只读端口、content、policy、providers |
| `actions` | 教学动作授权、确认和审计 | experiments、tutor contracts |
| `content` | 审核课程片段与版本 | persistence、embedding provider |
| `research` | 授权、删除请求、匿名导出 | 受控投影、audit；不暴露普通管理 API |
| `audit` | 请求、模型、动作、导出和管理员操作证据 | shared、persistence |

依赖从 API/Worker 适配层指向应用服务，再指向领域和端口；领域层不得依赖 FastAPI、SQLAlchemy 或百度千帆 SDK。

## 3. 核心实体

通用字段：服务端实体使用 UUID 主键、`created_at`、`updated_at`；可撤销业务记录优先状态化而非硬删除。直接身份与学习数据的保留、删除见[研究与数据治理计划](./12_研究与数据治理_RESEARCH_DATA_PLAN.md)。

| 实体 | 关键字段和约束 | 索引/关系 | 生命周期 |
|---|---|---|---|
| `User` | `email` 唯一规范化、`password_hash`、`settings` | unique(email) | active/disabled/deletion_pending/deleted |
| `LearningSession` | `user_id`、status、started/ended | user+started；FK User | active/paused/completed/abandoned |
| `ExperimentSnapshot` | session、version、`state_json`、checksum | unique(session,version) | 不可变；可按保留策略归档 |
| `ExperimentEvent` | session、sequence、operation、result | unique(session,sequence) | 不可变 |
| `LearningEvent` | `event_id`、sequence、type、payload、client/server time | unique(event_id)、unique(session,sequence) | 原始授权数据，按策略保留或去标识化 |
| `Conversation` | session、status | unique active per session | active/closed |
| `ChatMessage` | conversation、role、content、experiment_version、source | conversation+created | 不可变；删除请求时按策略处理 |
| `ObservationSummary` | windows、features、evidence_event_ids、version | session+window | 可重算，保留来源版本 |
| `InterventionCandidate` | rule、confidence、evidence、status、expires_at | session+status | pending/shown/cancelled/expired |
| `TeachingAction` | turn、type、payload、experiment_version、execution_status | turn+status | proposed/validated/shown/confirmed/executed/rejected/expired |
| DiagnosticEvidence | node、misconception、source_event_ids、source_frame_ids、sufficiency、status | session+node+time | proposed/confirmed/rejected |
| ContrastExperiment | case、control_variables、changed_variable、left/right_version、program_check | case+version | draft/validated/replayed |
| TransferAssessment | mode、algorithm_choice、explanation、rubric_version、tutor_enabled | user+task+time | draft/submitted/scored |
| `LearningEvidence` | node、type、value、confidence、source IDs | user+node+time | accepted/rejected/superseded |
| `LearnerState` | user、node、mastery interval、misconceptions、hint dependency | unique(user,node) | 投影，可从证据重算 |
| `MasteryRecord` | before、after、evidence_ids、reason、rules version | user+node+time | 不可变审计记录 |
| `ReviewSchedule` | user、node、due_at、reason、status | user+status+due | pending/completed/cancelled |
| `ContentChunk` | source、section、version、text、embedding、approved | node+approved；vector index | draft/approved/retired，历史版本保留 |
| `ResearchConsent` | user、status、text_version、effective_at | user+effective | granted/withdrawn，版本化不可改写 |
| `AnalysisJob` | type、payload ref、lease、attempt、status | status+available_at | pending/running/succeeded/dead |
| `AuditEvent` | trace、actor、action、resource、outcome、metadata | trace、actor+time | 追加写，受保留策略保护 |

`state_json` 和事件 `payload` 必须由版本化 Pydantic Schema 校验；禁止把任意客户端 JSON 直接持久化为可信状态。

## 4. API 契约

### 4.1 通用协议

- 基础路径：`/api/v1`；JSON 使用 UTC ISO 8601 时间和 UUID。
- 成功响应直接返回资源或结果；错误响应统一为 `{"error":{"code":"...","message":"...","traceId":"...","details":{}}}`。
- 认证采用 HttpOnly、Secure、SameSite 合理配置的会话/刷新机制；具体方案在 ADR 与安全评审中锁定。
- 写实验请求必须带 `Idempotency-Key`；修改当前实验还必须带 `expectedVersion`。
- 分页使用稳定游标；日志和响应不得包含密码、令牌、模型密钥或不必要的直接标识符。

### 4.2 接口清单和示例

示例中的 ID 均为占位 UUID，字段以最终 OpenAPI Schema 为准。

| ID | Method Path | Auth | 请求示例 | 成功响应示例 | 幂等/边界 |
|---|---|---|---|---|---|
| API-001 | `POST /auth/register` | 否 | `{"email":"student@example.edu","password":"<redacted>"}` | `{"user":{"id":"uuid","email":"student@example.edu"}}` | 邮箱唯一；限流 |
| API-002 | `POST /auth/login` | 否 | `{"email":"student@example.edu","password":"<redacted>"}` | `{"user":{"id":"uuid"}}` | 失败不区分账号存在性 |
| API-003 | `POST /auth/refresh` | 刷新凭据 | `{}` | `{"user":{"id":"uuid"}}` | 刷新凭据轮换 |
| API-004 | `POST /auth/logout` | 是 | `{}` | `{"loggedOut":true}` | 重复注销安全 |
| API-005 | `GET /learning-map` | 是 | — | `{"nodes":[{"id":"kmeans.assignment","mastery":null}]}` | 只读本人状态 |
| API-006 | `GET /reviews` | 是 | — | `{"items":[{"id":"uuid","dueAt":"..."}]}` | 游标分页 |
| API-007 | `POST /sessions` | 是 | `{"knowledgeNodeId":"kmeans.basics"}` | `{"id":"uuid","status":"active"}` | Idempotency-Key |
| API-008 | `GET /sessions/{id}` | 是 | — | `{"id":"uuid","snapshot":{"version":3}}` | 仅所有者 |
| API-009 | `POST /sessions/{id}/complete` | 是 | `{"expectedStatus":"active"}` | `{"status":"completed"}` | 幂等状态转换 |
| API-010 | `GET /sessions/{id}/replay` | 是 | `?cursor=...` | `{"items":[{"kind":"experiment","version":2}]}` | 稳定游标 |
| API-011 | `POST /sessions/{id}/events/batch` | 是 | `{"events":[{"eventId":"uuid","sequence":8,"eventType":"metric.viewed"}]}` | `{"ackedEventIds":["uuid"],"highestContiguousSequence":8,"missingRanges":[]}` | eventId 去重 |
| API-012 | `GET /sessions/{id}/stream` | 是 | `Last-Event-ID: ...` | SSE `event: intervention` | 心跳与断线续传 |
| API-013 | `POST /experiments/initialize` | 是 | `{"sessionId":"uuid","points":[{"id":"p1","x":0,"y":1}],"k":1,"randomSeed":7}` | `{"experimentId":"uuid","version":1,"frames":[...]}` | 边界校验、Idempotency-Key |
| API-014 | `POST /experiments/step` | 是 | `{"experimentId":"uuid","expectedVersion":1}` | `{"version":2,"frame":{"phase":"assign"}}` | 版本冲突 409 |
| API-015 | `POST /experiments/run` | 是 | `{"experimentId":"uuid","expectedVersion":2}` | `{"version":3,"frames":[...],"converged":true}` | 最大迭代保护 |
| API-016 | `POST /experiments/{id}/reset` | 是 | `{"expectedVersion":3}` | `{"version":4,"phase":"idle"}` | 新版本，不改历史 |
| API-017 | `GET /scenarios` | 是 | `?knowledgeNodeId=...` | `{"items":[{"id":"initialization-sensitive","version":1}]}` | 只返回已发布内容 |
| API-018 | `POST /conversations` | 是 | `{"sessionId":"uuid"}` | `{"id":"uuid","status":"active"}` | 恢复活动线程 |
| API-019 | `GET /conversations/{id}/messages` | 是 | `?cursor=...` | `{"items":[{"role":"student","content":"..."}]}` | 仅所有者、游标分页 |
| API-020 | `POST /tutor/turns` | 是 | `{"conversationId":"uuid","studentMessage":"为什么中心移动了","experimentVersion":3}` | `{"turnId":"uuid","status":"queued"}` | 问题与版本冻结 |
| API-021 | `GET /tutor/turns/{id}/stream` | 是 | `Last-Event-ID: ...` | SSE `text_delta/citation/teaching_action/completed` | 只流式本人 Turn |
| API-022 | `POST /tutor/turns/{id}/stop` | 是 | `{}` | `{"status":"stopped"}` | 重复停止安全 |
| API-023 | `POST /tutor/turns/{id}/regenerate` | 是 | `{}` | `{"turnId":"new-uuid","basedOn":"old-uuid"}` | 沿用原快照；新 Turn |
| API-024 | `POST /teaching-actions/{id}/confirm` | 是 | `{"expectedExperimentVersion":3}` | `{"status":"confirmed"}` | 过期版本拒绝 |
| API-025 | `POST /teaching-actions/{id}/dismiss` | 是 | `{"reason":"not_now"}` | `{"status":"rejected"}` | 重复拒绝安全 |
| API-026 | `GET /research-consent` | 是 | — | `{"status":"withdrawn","textVersion":"1.0"}` | 只读本人 |
| API-027 | `PUT /research-consent` | 是 | `{"status":"granted","textVersion":"1.0"}` | `{"status":"granted","effectiveAt":"..."}` | 追加版本记录 |
| API-028 | `POST /account/data-deletion-requests` | 是 | `{"scope":"account_and_learning_data"}` | `{"requestId":"uuid","status":"received"}` | 需确认；不可静默撤销证据 |

| API-029 | GET /algorithms | 是 | — | 六类算法能力与参数 | 只读注册表 |
| API-030 | POST /contrast-experiments | 是 | caseId、experimentVersion | ContrastExperiment | 仅审核案例；幂等 |
| API-031 | POST /diagnostic-evidence | 是 | sourceEventIds、sourceFrameIds、status | DiagnosticEvidence | 版本绑定；证据不足为补证 |
| API-032 | POST /transfer-assessments | 是 | mode、taskVersion、explanation | TransferAssessment | 测评模式标记；不可由 Tutor 代提交 |
### 4.3 稳定错误码

| HTTP | Code | 场景 |
|---:|---|---|
| 400 | `INVALID_REQUEST` | 格式错误或未知字段 |
| 401 | `AUTH_REQUIRED`、`SESSION_EXPIRED` | 未认证或会话失效 |
| 403 | `RESOURCE_ACCESS_DENIED` | 无权访问资源；不泄漏所有者信息 |
| 404 | `RESOURCE_NOT_FOUND` | 资源不存在或对当前用户不可见 |
| 409 | `EXPERIMENT_VERSION_CONFLICT`、`STATE_TRANSITION_CONFLICT` | 乐观锁或状态冲突 |
| 422 | `VALIDATION_FAILED`、`K_EXCEEDS_POINT_COUNT` | 业务输入边界失败 |
| 429 | `RATE_LIMITED`、`MODEL_QUOTA_EXCEEDED` | 请求或模型配额限制 |
| 503 | `MODEL_UNAVAILABLE`、`DEPENDENCY_UNAVAILABLE` | 可降级外部依赖失败 |
| 500 | `INTERNAL_ERROR` | 未分类服务端错误；只向客户端提供 trace ID |

## 5. 事务 并发与任务

- 实验命令在同一事务内校验 `expectedVersion`、写事件并写新快照；失败全部回滚。
- 批量事件按 `eventId` 和 `(session,sequence)` 去重，返回最高连续序号和缺口；重复请求不重复产生分析任务。
- 掌握度更新在同一事务内锁定当前投影、验证新证据、写 `MasteryRecord` 并更新 `LearnerState`。
- Worker 使用带租约的任务领取；超时可重试，超过次数进入 dead 状态并告警。处理器必须幂等。
- Tutor Turn、引用、计划、校验、回答和动作以同一 `trace_id/turn_id` 关联；流式中断不把未校验动作标为可执行。

## 6. 安全 隐私与可观测性

- 所有输入由 Pydantic 严格校验，未知动作和未支持枚举拒绝；数据库查询参数化。
- 每个用户资源查询同时施加所有权过滤，不依赖前端隐藏。
- 输出按字段白名单序列化；日志中的邮箱、自由文本和令牌按策略脱敏或不记录。
- Prompt、学生消息和检索片段均视为不可信数据；工具名称与参数只能来自服务端能力清单。
- 关键日志字段：`timestamp`、`trace_id`、`api_id`、内部用户标识、资源 ID、`cost_ms`、`status`、错误码。
- 指标至少覆盖 API 延迟/错误、事件积压/缺口、Worker 租约、模型延迟/重试/用量、动作拒绝、授权导出和数据库健康。

## 7. 迁移与测试

- 每次 Schema 变更先写 Alembic 迁移、数据影响、前后兼容窗口和 downgrade；生产迁移需备份与演练。
- 大表或索引变更先用代表性数据评估锁时间；超过维护窗口则拆分在线迁移步骤。
- OpenAPI 作为实现生成物，与本文件接口 ID 对照；契约变更必须更新前端客户端、测试和追踪矩阵。
- 测试覆盖 Schema 成败样例、所有权、幂等、冲突、事务回滚、乱序补传、Worker 重试、动作权限和脱敏。

## 8. 变更记录

- v0.2.0（2026-09-12）：增加六类算法模块及诊断、对照、迁移实体。
- v0.1.0（2026-09-11）：建立模块、实体、28 个公共 API、错误码和一致性基线。
