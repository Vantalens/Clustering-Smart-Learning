# 聚类智学——认知驱动的聚类算法智能教学与可视化实验平台后端结构规范

版本：v0.9.0
状态：待评审
最后更新：2026-10-11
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

定位说明：本文同时包含目标结构和当前实现契约。PR #13 已将数据库、身份、实验、事件、Tutor Stub、研究及观察的本地合成实现合入 `main`；学习证据与复习投影见 ADR-012 及后续短期 PR。真实 PostgreSQL 候选验收、教育审核和独立评审仍未完成。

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

依赖从 API/Worker 适配层指向应用服务，再指向领域和端口；领域层不得依赖 FastAPI、SQLAlchemy 或 DeepSeek 的原始协议与 SDK。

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
- 成功响应直接返回资源或结果；兼容现有 `/api/v1` 的扁平错误响应 `{"code":"...","message":"...","trace_id":"...","details":{}}`。
- 候选模式使用数据库保存 SHA-256 哈希的 256 位随机访问凭据和轮换刷新凭据；Cookie 均为 HttpOnly、SameSite=Lax，候选环境必须 Secure。访问凭据短期有效，刷新凭据每次使用后作废，重放撤销所属会话。Cookie 域为本站，服务端不记录明文令牌。
- Cookie 认证写请求要求精确匹配 `Origin` 与站点来源，并用 `X-CSRF-Token` 校验会话绑定的 CSRF 哈希。登录与注册同样检查来源。跨源前端仅允许明确配置的站点来源及凭据 CORS。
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
| API-005 | `GET /learning-map` | 是 | — | `{"catalogVersion":"draft-1","nodes":[{"id":"kmeans.assignment","label":"K-Means 分配","prerequisiteIds":["distance.basics"],"contentStatus":"pending_review","mastery":null}]}` | 只读本人状态；无合格证据为未评估；规则见 ADR-012 |
| API-006 | `GET /reviews` | 是 | `?cursor=...&limit=20` | `{"items":[{"id":"uuid","knowledgeNodeId":"kmeans.assignment","dueAt":"...","reason":"reinforce"}],"nextCursor":null}` | 本人待复习项，按到期时间和 ID 稳定游标分页；规则见 ADR-012 |
| API-007 | `POST /sessions` | 是 | `{"knowledgeNodeId":"kmeans.assignment"}` | `{"id":"uuid","status":"active"}` | Idempotency-Key |
| API-008 | `GET /sessions/{id}` | 是 | — | `{"id":"uuid","latestExperimentId":"uuid","latestExperimentVersion":3,"nextEventSequence":8}` | 仅所有者；快照另取 API-033 |
| API-009 | `POST /sessions/{id}/complete` | 是 | `{"expectedStatus":"active"}` | `{"status":"completed"}` | 幂等状态转换 |
| API-010 | `GET /sessions/{id}/replay` | 是 | `?cursor=...&limit=50` | `{"items":[{"kind":"experiment","version":2}],"nextCursor":null}` | 以服务端时间、类型、记录 ID 和序号组成稳定游标；每页 1–100 条；游标无效返回 422 |
| API-011 | `POST /sessions/{id}/events/batch` | 是 | `{"events":[{"eventId":"uuid","sequence":8,"eventType":"metric.viewed"}]}` | `{"ackedEventIds":["uuid"],"highestContiguousSequence":8,"missingRanges":[]}` | eventId 去重 |
| API-012 | `GET /sessions/{id}/stream` | 是 | `Last-Event-ID: ...`；`Origin` 与 `X-CSRF-Token` | SSE `intervention` 含 `sequence/candidateId/sessionId/experimentId/experimentVersion/ruleCode/prompt/evidenceEventIds/expiresAt`；无事件时心跳 | 读取会记录送达，故按写操作保护；本人会话、序号续传；过期/取消候选会使序号跳号；心跳后关闭，由前端间隔轮询 |
| API-013 | `POST /experiments/initialize` | 是 | `{"sessionId":"uuid","dataset":{"datasetVersion":"v1","points":[{"id":"p1","x":0,"y":1}]},"algorithm":"kmeans","configuration":{"k":1},"randomSeed":7}` | `{"experimentId":"uuid","version":1,"frames":[...]}` | algorithm 缺省为 kmeans；专用配置、边界校验、Idempotency-Key |
| API-014 | `POST /experiments/step` | 是 | `{"experimentId":"uuid","expectedVersion":1}` | `{"version":2,"frame":{"phase":"assign"}}` | 版本冲突 409 |
| API-015 | `POST /experiments/run` | 是 | `{"experimentId":"uuid","expectedVersion":2,"maxFrames":100}` | `{"version":3,"frames":[...],"converged":false,"terminationReason":"frame_limit"}` | 非 K-Means 默认最多 100 帧；可用新版本续跑 |
| API-016 | `POST /experiments/{id}/reset` | 是 | `{"experimentId":"uuid","expectedVersion":3}` | `{"version":4,"frame":{"payload":{"phase":"idle"}}}` | K-Means 回 idle；其他算法回 initialized；新版本不改历史 |
| API-017 | `GET /scenarios` | 是 | `?knowledgeNodeId=...` | `{"items":[{"id":"initialization-sensitive","version":1}]}` | 只返回已发布内容 |
| API-018 | `POST /conversations` | 是 | `{"sessionId":"uuid"}` | `{"id":"uuid","status":"active"}` | 恢复活动线程 |
| API-019 | `GET /conversations/{id}/messages` | 是 | `?cursor=...` | `{"items":[{"role":"student","content":"..."}]}` | 仅所有者、游标分页 |
| API-020 | `POST /tutor/turns` | 是 | `Idempotency-Key`；`{"conversationId":"uuid","studentMessage":"为什么中心移动了","experimentId":"uuid","experimentVersion":3,"frameId":"uuid"}` | `{"turnId":"uuid","status":"queued"}` | 实验、版本和当前可见帧均必填并校验归属；历史帧可提问；重试复用幂等键 |
| API-021 | `GET /tutor/turns/{id}/stream` | 是 | `Last-Event-ID: ...`；`Origin` 与 `X-CSRF-Token` | SSE `text_delta/citation/teaching_action/usage/completed` | 首次读取会生成并保存事件，因此按写操作保护；前端使用 fetch 流，不能直接用不支持自定义 CSRF 头的 EventSource |
| API-022 | `POST /tutor/turns/{id}/stop` | 是 | `{}` | `{"status":"stopped"}` | 重复停止安全 |
| API-023 | `POST /tutor/turns/{id}/regenerate` | 是 | `{}` | `{"turnId":"new-uuid","basedOn":"old-uuid"}` | 沿用原快照；新 Turn |
| API-024 | `POST /teaching-actions/{id}/confirm` | 是 | `{"expectedExperimentVersion":3}` | `{"status":"confirmed","action":{...}}` | 只记录本人对当前版本建议的确认并返回经过白名单校验的动作；不直接改写实验；过期版本返回 409 |
| API-025 | `POST /teaching-actions/{id}/dismiss` | 是 | `{"reason":"not_now"}` | `{"status":"rejected"}` | 本人拒绝并审计；重复拒绝安全，已确认不能改为拒绝 |
| API-026 | `GET /research-consent` | 是 | — | `{"status":"not_granted","textVersion":"1.0","effectiveAt":null,"enabled":false}` | 默认未授权，只读本人 |
| API-027 | `PUT /research-consent` | 是 | `{"status":"granted","textVersion":"1.0"}` 或 `{"status":"withdrawn","textVersion":"1.0"}` | `{"status":"granted","effectiveAt":"...","enabled":true}` | 追加版本记录；授予须开启研究授权开关，撤回随时可用；同状态重试幂等 |
| API-028 | `POST /account/data-deletion-requests` | 是 | `Idempotency-Key`；`{"scope":"account_and_learning_data","confirm":true}` | `{"requestId":"uuid","status":"received"}` | 明确确认后仅登记处理请求，不直接删除；重复请求复用幂等键 |

| API-029 | GET /algorithms | 是 | — | 六类算法能力与参数 | 只读注册表 |
| API-030 | POST /contrast-experiments | 是 | caseId、experimentVersion | ContrastExperiment | 仅审核案例；幂等 |
| API-031 | POST /diagnostic-evidence | 是 | sourceEventIds、sourceFrameIds、status | DiagnosticEvidence | 版本绑定；证据不足为补证 |
| API-032 | POST /transfer-assessments | 是 | mode、taskVersion、explanation | TransferAssessment | 测评模式标记；不可由 Tutor 代提交 |
| API-033 | GET /experiments/{id} | 是 | — | 完整不可变帧快照 | 仅所有者；用于刷新和冲突恢复 |
| API-034 | GET /sessions | 是 | `?limit=20` | 最近学习会话列表 | 仅本人；学习首页入口 |
| API-035 | GET /proactive-settings | 是 | — | `{"enabled":false}` | 本人设置，默认关闭 |
| API-036 | PUT /proactive-settings | 是 | `{"enabled":true}` | `{"enabled":true}` | Origin/CSRF；关闭时取消待处理候选，包括已送达但未响应的提示 |
| API-037 | POST /sessions/{id}/interventions/{id}/respond | 是 | `{"response":"dismissed"}` | `{"status":"dismissed"}` | 本人响应；接受/忽略/关闭幂等，异种重复 409 |
| API-038 | GET /learning-tasks/{taskId} | 是 | — | 固定任务版本、预测与解释选项 | 当前仅 `kmeans-assignment-pilot/program-v1`，状态为程序核验而非教师审核 |
| API-039 | POST /learning-tasks/{taskId}/attempts | 是 | `Idempotency-Key`；sessionId、prediction | attempt、实验 ID/版本、第一次分配 frameId 与程序结果 | 本人会话；服务端固定数据、中心和种子并运行至完成；重试不重复实验 |
| API-040 | POST /learning-attempts/{attemptId}/complete | 是 | explanation | 两类分数、证据 ID、掌握区间与复习项 | 本人尝试；解释完成后不可改写；证据与掌握投影同事务提交 |
| API-044 | GET /challenges | 是 | — | 可见版本、问题与评分量规目录、本人 activeAssessment 最小标识 | 只显示摘要仍有效的 approved；显式本地合成账号例外；未完成测评可恢复/放弃 |
| API-045 | POST /challenges/attempts | 是 | sessionId、releaseId、caseId、mode、prediction | 不可变原预测与 attemptId | Origin/CSRF、Idempotency-Key；测评开始取消未完成 Tutor 回合及主动提示 |
| API-046 | GET /challenges/attempts/{id} | 是 | — | 原题、量规、双侧快照、答案与核验状态 | 仅本人；未完成测评隐藏程序真值 |
| API-047 | POST /challenges/attempts/{id}/run | 是 | — | 两个实验版本与帧、核验器版本 | attempt 状态锁实现可重试幂等；内容撤回阻断写入 |
| API-048 | POST /challenges/attempts/{id}/submit | 是 | conclusion、explanation、evidenceFrameIds | 结构化核验、transferEligible 与待人工解释评分 | 仅本人未尝试过的案例计 transfer；熟悉案例计 practice；仅引用两侧实际完成帧；重复同答案幂等，改写返回 409 |
| API-049 | POST /challenges/attempts/{id}/abandon | 是 | — | abandoned 状态 | 可重试；解除该测评的账号 Tutor 禁用 |

API-030/032 保留为既有规划编号，不复用；当前学生对照与迁移路径通过 API-044～049 实现。PR #33 已发布的 API-038～040 保持原含义；本 PR 合并前草稿的 038～043 映射为 044～049，历史证据不改写，HTTP 路径不变。内容导入/撤回、共享预算和合成删除只由受控 CLI 或内部服务处理；其版本、人工门禁和回滚约束见 [GAP 实施契约](./27_GAP-008_015_IMPLEMENTATION.md)。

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

- TASK-005 初始迁移先建立账号、认证会话/轮换记录、学习会话、实验及其命令/不可变帧、幂等记录和学习事件。外键均有所有者约束，后续 Tutor/研究表另由相应任务迁移添加。
- 候选环境要求 `PERSISTENCE_MODE=postgres` 和有效 `DATABASE_URL`，启动前检查迁移版本；内存模式仅供隔离测试和本地演示。实验行在事务内锁定；命令、版本、快照帧和幂等响应同事务提交。
- K-Means `initialization=manual` 时，`initialCenters` 必须依次包含 `c1` 至 `cK` 的有限二维坐标；快照配置按公共契约保存，重放时复用这些中心。未提供手动中心的既有请求和扁平错误响应保持兼容。
- API-029 返回六类算法的能力与帧粒度。初始化请求的 `algorithm` 与专用 `configuration` 必须一致；DBSCAN 与凝聚式层次聚类提供完整逐步帧，GMM、谱聚类与模糊 C-Means 提供首轮、末轮及完成等关键阶段帧。非 K-Means 的连续运行一次至多返回 100 帧，允许带相同版本继续运行。跨算法只比较数据、关键证据与结论，指标保持各自语义。
- 程序核验评估把任务 ID/版本、预测、两个独立证据来源 ID、实验 ID/版本、第一次分配帧、程序结果、解释和分数保存到 `learning_assessment_attempts`。预测提交后先运行固定实验，解释提交时依据保存的程序结果评分；两类证据在同一事务中写入并只触发一次掌握投影。预测阶段、运行失败、越权或版本冲突均不得写入证据。`program_verified` 只表示答案可由程序复现，不代表教师已审核。
- Tutor Stub 阶段的 Conversation 仅绑定当前用户的学习会话；Turn 冻结 `experimentId`、版本、学生当前可见的精确 `frameId` 与问题。API 不再从会话最新实验推断提问帧；服务端校验帧属于本人会话中的指定实验和版本，允许对不可变历史帧提问。知识检索节点由冻结实验算法通过 `learning.catalog` 的唯一映射确定：`kmeans.assignment`、`dbscan.neighborhood`、`agglomerative.linkage`、`gmm.responsibility`、`spectral.graph` 或 `fcm.membership`；学习会话的初始知识节点不控制 Tutor 检索，目标节点没有审核内容时保持空检索并按事实降级，不回退到其他算法。流式事件先落库后按序号 SSE 输出，可用 `Last-Event-ID` 续接；停止和重生成保留原快照锚点。只检索 `approved` 内容；当前未获教学审核的课程草稿不能进入回答。Stub 仅从帧中构造可核验事实，无法形成事实时确定性降级。DeepSeek 适配按 [ADR-015](./25_架构决策_ADR-015_DeepSeek提供方.md) 保持默认关闭；本地仅允许明确列入白名单的合成账号进行有限次数测试，真实学习者接入须先完成外部数据处理、教学与预算验收。教学动作公开契约携带 `experimentId`、`experimentVersion` 和 `frameId`；服务端生成、旧事件兼容读取和确认时都与 Turn/动作行锚点核对。确认型动作在完整锚点、所有者、动作类型和参数均通过校验后返回给前端草稿，确认操作本身不运行实验命令；前端如应用变更，仍须走实验写接口及 expectedVersion。
- 实验初始化、读取、单步、运行、重置以及 PostgreSQL 就绪探测包含同步算法或 SQLAlchemy 调用，必须声明为 FastAPI 同步路径操作，由框架受控线程池调度；不得在 `async def` 路由中直接执行同步 store/数据库工作。事务、幂等和版本语义不因调度方式改变。候选环境仍须分别测六算法、长历史、并发运行和健康接口延迟。
- 多轮追问在创建 Turn 的事务中冻结同一所有者、Conversation 和 Experiment 的最近至多 3 个已完成回合 ID。生成时重验所有权与状态，只用历史问题识别受限主题和回合的版本/帧引用，不复用旧回答或旧版本数值；当前回答依旧由当前冻结帧和已审核片段支持。无历史、跨实验或旧格式锚点按单轮处理。重生成沿用冻结历史集合，不改公开 API 或数据库模式。
- Tutor 流按 [ADR-016](./26_架构决策_ADR-016_Tutor生成事务边界.md) 先在短事务内认领回合，再于事务外调用 Provider，最后在短事务内校验令牌、证据和版本并保存事件。处理中停止会撤销认领；并发续传等待同一结果，过期认领仅用 Stub 降级。`TURN_IN_PROGRESS`（409）表示等待上限已到，客户端保留回合 ID 和 SSE 序号后重试。跨进程总预算仍按 ADR-015 的独立门禁处理。
- 研究授权、撤回和删除请求用追加记录保存，不随 Tutor 对话或学习会话自动开启。真实研究导出在保存期限、审批版本、字段字典和双人复核条件具备前关闭；本地合成导出只包含显式标记的 `.invalid` 测试账号，并使用运行时盐化伪名和字段白名单，不包含邮箱、自由文本、原始点坐标、会话凭据或密钥。
- Observer 只读取已确认的结构化学习事件，用会话租约和最后处理序号避免重复投影；每条困难候选记录规则版本、事件 ID、当前实验 ID/版本和到期时间。主动帮助默认关闭，候选必须通过可见性、输入、动画、刚提问、未读、版本、120 秒冷却及 20 分钟 3 次频率门控。首次提示仅询问是否需要帮助；学生提问取消未送达候选。API-012 只输出已落库且仍有效的本人候选，不从浏览器录屏或自由文本推断情绪人格。
- 初始迁移的 downgrade 仅供空库演练，真实数据回滚优先应用回退或备份恢复；执行任何会删表的 downgrade 前另行确认。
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

- v0.9.0（2026-10-11）：同步已合入的 PR #33，保留 API-038～040，新增双侧挑战编号为 API-044～049；保持主线 0007 迁移不变，产品准备度表接续为 0008，历史草稿与证据编号不改写。
- v0.5.1（2026-10-11）：补录账号主动提示测评锁与 transferEligible；同题无辅助复习不计新案例迁移，保留独立验收边界。
- v0.5.0（2026-10-11）：补录 API-038～043、不可变预测/解释与实际帧评分、服务端测评 Tutor 禁用及内容撤回边界；实现与本地证据尚未作为固定 main 候选发布。
- v0.8.0（2026-10-11）：实验与数据库阻塞路径改用同步路由线程池调度；教学动作增加完整实验/版本/帧锚点及旧事件读取兼容。
- v0.7.0（2026-10-10）：新增 API-038～040 与 `0007` 尝试表，贯通程序核验预测、固定实验、解释、证据、掌握投影、复习和再测。
- v0.6.0（2026-10-10）：Tutor 检索节点改由冻结实验算法的六算法映射决定；缺少审核内容时不跨算法回退。
- v0.5.0（2026-10-10）：API-020 要求提交并校验学生当前可见的精确帧，支持历史帧提问且不再推断会话最新帧。
- v0.4.0（2026-10-08）：移除千帆实现边界，改以 ADR-015 约束 DeepSeek 服务端适配和默认 Stub。
- v0.3.0（2026-10-04）：同步 API-005/006 的只读响应、ADR-012 及 PR #13 已合入的实现边界。
- v0.2.0（2026-09-12）：增加六类算法模块及诊断、对照、迁移实体。
- v0.1.0（2026-09-11）：建立模块、实体、28 个公共 API、错误码和一致性基线。
