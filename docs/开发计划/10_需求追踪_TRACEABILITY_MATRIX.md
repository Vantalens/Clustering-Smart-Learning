# 聚类智学——认知驱动的聚类算法智能教学与可视化实验平台需求追踪矩阵

版本：v0.17.1
状态：保留固定主线 CI 历史，GAP-008～015 已提交 PR #34，当前 CI 与审核见 PR 交付记录；15 项 REQ 的完整验收仍在实施中
最后更新：2026-10-11
适用年度：2027 年度四川大学大学生创新训练计划
Owner：卢欣悦
Reviewer：尧望

## 1. 使用规则

本矩阵建立 `REQ → FLOW → TASK → API/COMPONENT → TEST → REL` 计划链路。计划覆盖率表示“是否已有计划映射”，不表示实现或测试已经完成。各行建立时为 `todo`，后续状态以该行实际证据为准。

2026-10-09 固定核对的 `main` 为 `e1bf4ad5296a7081ff404890120ac5a16c4cce2d`，已包含 PR #30/#31；[PR #31 最终分支 CI 37897813196](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37897813196) 与 [合并后 main CI 37898169770](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37898169770) 均八项成功。唯一计划外部提供方为 DeepSeek，默认 Stub；事务外调用与一次性合成恢复已验证，真实供应商、共享预算和完整候选验收仍开放。边界及任务拆分见 [2026-10-09 进度报告](../阶段报告/S6/PROJECT_PROGRESS_WORKPACKAGES_2026-10-09.md)。合并及自动测试不自动计为完整需求验收。

- REQ、FLOW、TASK、API、TEST、REL 和风险编号不得复用；新增 2027 年度申报边界与创新研究项必须保持可追踪。
- 状态只允许 `todo`、`in_progress`、`in_review`、`done`、`blocked`。
- TASK 进入 `in_progress` 前补充 `rg` 与静态调用关系检查；进入 `in_review` 前补充实际 Review、Issue、覆盖率和证据。
- 计划路径不能作为完成证据；只有实际命令、报告、截图、日志、SHA 或签署记录可填入证据字段。

## 2. 正向追踪矩阵

| REQ | FLOW | TASK | API/组件 | TEST | REL | 主模块 | Reviewer | Impact/Static Check | Review/Issue/Coverage | 状态 |
|---|---|---|---|---|---|---|---|---|---|---|
| REQ-001 | FLOW-001 | TASK-005,014,015 | API-001–004；auth pages/guards | TEST-001,002 | REL-002 | auth | 尧望 | PR #13 的账号所有权、CSRF、刷新轮换与 Web 请求边界已进入 `main` | PR #17 DSN 路由保护及 PostgreSQL 集成已合入，最终 CI 五项成功、PG 9 passed；限流、候选 HTTPS 和独立安全检查待完成 | in_progress |
| REQ-002 | FLOW-002,007 | TASK-015,020,031,033 | API-005,006；learning map | TEST-003,016,017 | REL-002,005 | learning | 卢欣悦 | PR #20 的学习地图、合成掌握投影与本人复习入口已进入 `main` | 最终 CI 五项成功、PostgreSQL 9 passed；课程节点/评分来源与教育规则审核、完整浏览器教学路径待完成 | in_progress |
| REQ-003 | FLOW-003 | TASK-004,010–013 | API-013–017、033；canvas/controls/metrics/timeline | TEST-005,006 | REL-001 | frontend/experiments | 尧望 | K-Means 工作台、服务端手动中心、快照读取、冲突处理与 PR #22 下拉框样式已进入 `main` | PR #18 已合入；Edge 内存用例 7 passed/1 skipped，PostgreSQL 浏览器用例 1 passed，Windows 进程树测试 6 passed；隐藏页观察、其他浏览器与候选环境仍待验收 | in_progress |
| REQ-004 | FLOW-003 | TASK-006–010；六类扩展见 TASK-042、044、045 | API-013–017、029；algorithm engine | TEST-004–006、025、027、028 | REL-001 | algorithm | 尧望 | 六类专用配置、阶段输出、持久化回放和双端金样例已进入 `main`；PR #19 性能与 #21 收敛语义修正已合并 | PR #19 的 500 点完整帧一致、PR #21 最终 CI 和 main CI 通过；候选 P95 和非作者算法复核仍待完成 | in_progress |
| REQ-005 | FLOW-002,003,006 | TASK-004,005,016–020 | API-007–011、033、034；event collector/replay | TEST-007–009 | REL-002 | sessions/events | 尧望 | 会话所有权、事务回滚、乱序去重、游标回放、离线队列及 PR #17 数据库集成已进入 `main` | PR #18 浏览器验证离线事件补传、重复事件只回放一次及隔离上下文恢复；真实跨设备网络、页面隐藏时长与 API-012 仍待完成 | in_progress |
| REQ-006 | FLOW-004 | TASK-004,021–026 | API-018–023；Tutor/knowledge/LLMProvider | TEST-010–012 | REL-003 | tutor | 尧望 | PR #14 的冻结帧/历史、审核片段、SSE、降级、拒答和单点高亮已进入 `main`；PR #28 将计划提供方改为 DeepSeek；PR #31 按 ADR-016 将外呼移出事务并增加认领、停止/过期恢复和 0006 迁移 | 合成 Harness 50/50；固定主线 API 237 passed/6 skipped、覆盖率 93.22%，独立 PostgreSQL 12 passed；PR #31 分支及主线八项 CI 成功，无未解决评审线程；人工量表、真实账号、跨进程预算、停止用量审计、隐私与候选独立验收仍缺 | in_progress |
| REQ-007 | FLOW-004,005 | TASK-004,024,027 | API-021,024,025；action executor/card | TEST-013 | REL-003 | actions | 尧望 | 白名单建议、确认卡、动作所有权、版本 409、拒绝审计及冻结单点高亮已进入 `main` | PR #14 最终分支 PostgreSQL 浏览器 2 项通过，其中 1 项覆盖 TEST-013 自动高亮；确认写入/重置、旧版本及超额动作仍缺完整浏览器验收，教育与权限独立审核待完成 | in_progress |
| REQ-008 | FLOW-005 | TASK-017,028–030 | API-011,012,035–037；observer/policy | TEST-014,015 | REL-005 | observer/policy | 尧望 | 已检查事件范围、同实验锚定、默认关闭、勿扰与版本门控 | API/Worker/前端合成测试通过；PostgreSQL 调度、浏览器 E2E、教育审核及独立验收待完成 | in_progress |
| REQ-009 | FLOW-007 | TASK-005,024,031 | API-005,006；evidence/mastery/review | TEST-016 | REL-005 | evidence/learning | 刘可欣 | PR #20 的学习证据、掌握投影与复习项已进入 `main`，输入来自内部核验记录 | 合成规则与数据库关系已验证；课程/评分来源审核、教师确认、完整复习效果与学习者验收待完成 | in_progress |
| REQ-010 | FLOW-007 | TASK-033,034 | API-017,038–043；challenge/prediction/reflection | TEST-017 | REL-005 | challenge | 尧望 | 本轮检查实际双侧实验、不可变预测/答案、版本化题目和结构化评分；详见 GAP 交付记录 | 24 个合成固定案例持久化回放与测评禁用 Tutor 已验证；解释人工评分、教师审核和独立验收待完成，未合入 main | in_progress |
| REQ-011 | FLOW-008 | TASK-005,035,036 | API-026–028；research export CLI | TEST-018,019 | REL-005 | research | 卢欣悦 | 已检查默认未授权、撤回/删除登记和 `.invalid` 合成导出白名单 | SQLite/API/Web 合成测试通过；真实保存期限/审批、删除执行、双人复核待完成 | in_progress |
| REQ-012 | FLOW-009 | TASK-002,003,022,025,032,037–040 | 全部 API 通用协议；infra/audit/fallback | TEST-020–023 | REL-001–005 | infra/quality | 卢欣悦 | PostgreSQL、双模式浏览器、算法性能及依赖安全修复已入主线；PR #30 新增一次性合成库备份恢复，PR #31 扩展至 0006 并验证 Tutor 外呼期间并发/停止 | 固定主线八项 CI 成功，恢复核验 19 表且审计工件已上传，Web/Python 依赖审计通过；TEST-021 仅有合成 CI 子集，候选 RTO/RPO、500 点 P95、完整故障注入、独立安全和 TEST-022 仍待完成 | in_progress |
| REQ-013 | FLOW-010 | TASK-001,041,047,048 | 年度来源登记、容量表、申报证据包 | TEST-024,030,031 | REL-005 | research/docs | 卢欣悦 | 本轮检查留出拆分、三条件样本配对、指标边界、源摘要和签署门禁 | 提供待审核量规、空评测模板、评测器和可校验本地归档；真实研究、年度政策、独立签署及非作者复现未完成 | in_progress |
| REQ-014 | FLOW-003,004,007 | TASK-042–046 | DiagnosticEvidence、ContrastExperiment、算法事实校验 | TEST-025–029,031 | REL-003–005 | algorithm/tutor | 刘可欣 | 六算法确定性帧、关键阶段双端契约、PR #16 的 24 个 `pending_review` 离线案例及 PR #23 共享 `k` 清单修复已进入 `main` | PR #16/#23 与合并后 main 的 CI 成功，固定输入在 Windows/Linux 锁定依赖环境有金值；教师逐例审核、非作者数学复核与双侧持久化学生路径仍缺 | in_progress |
| REQ-015 | FLOW-003,007 | TASK-042,044–048 | 六类算法能力矩阵、TransferAssessment、测评模式 | TEST-025,027–031 | REL-003–005 | curriculum/research | 刘可欣 | 六类能力接口、专用前端阶段视图与 PR #16 的离线对照案例已进入 `main` | 案例仍为 `pending_review`；无辅助测评、评分量表、教师审核与研究验收待完成 | in_progress |

## 3. 流程反向覆盖

2026-10-11 提交补充：REQ-002/006/014 的内容包、共享预算和可见帧锚定，REQ-009/010/015 的程序核验证据与服务端测评禁用，REQ-011 的合成删除闭环，REQ-001/012 的 HTTPS、限流、故障告警与测试，见 [PR #34 交付记录](../阶段报告/S6/GAP_PR_DELIVERY_2026-10-11.md)和[提交前 GAP 交付记录](../阶段报告/S6/GAP_008_015_DELIVERY_2026-10-11.md)。这些实现和自动证据不覆盖原行的真实审核/候选验收条件，也不冒充已合入 main 的 CI。

| FLOW | 需求 | 测试 | 异常重点 |
|---|---|---|---|
| FLOW-001 | REQ-001 | TEST-001,002 | 重复邮箱、弱密码、会话失效、越权 |
| FLOW-002 | REQ-002,005 | TEST-003,009 | 空状态、资源损坏、跨设备恢复 |
| FLOW-003 | REQ-003,004,005 | TEST-004–008 | 参数、并发冲突、离线和版本一致性 |
| FLOW-004 | REQ-006,007 | TEST-010–013 | 模型故障、错误 Schema、注入和动作越权 |
| FLOW-005 | REQ-007,008 | TEST-013–015 | 过期候选、勿扰、冷却和频率 |
| FLOW-006 | REQ-005 | TEST-007,009 | 缺口、错位、无权限和部分恢复 |
| FLOW-007 | REQ-002,009,010 | TEST-003,016,017 | 内容失效、证据不足和评分不确定 |
| FLOW-008 | REQ-011 | TEST-018,019 | 保存失败、撤回、删除请求和导出排除 |
| FLOW-009 | REQ-012 | TEST-020–023 | 外部依赖、恢复失败、核心闭环和回滚 |
| FLOW-010 | REQ-015 | TEST-025,027,028,030,031 | 算法能力差异、指标不可比和版本过期 |
| FLOW-011 | REQ-014 | TEST-026,027,029,031 | 证据不足、程序检查失败、对照回放和解释评分 |

## 4. 计划覆盖率

| 指标 | 分子/分母 | 计划覆盖率 | 完成覆盖率 |
|---|---:|---:|---:|
| REQ 有 FLOW | 15/15 | 100% | 0% |
| REQ 有 TASK | 15/15 | 100% | 0% |
| REQ 有 TEST | 15/15 | 100% | 0% |
| FLOW 有 TEST | 11/11 | 100% | 0% |
| REQ 有 REL | 15/15 | 100% | 0% |

完成覆盖率只有在对应项状态为 `done` 且存在可核验记录后更新。不得把本表的 100% 计划覆盖率表述为测试通过率或代码覆盖率。

## 5. 变更控制

- 新增 REQ 时，同一变更必须新增 FLOW/TASK/TEST/REL 映射或将 Gate 标记 blocked。
- 删除需求只能标记 `deprecated` 并保留历史链路。
- API 或公共类型变化必须列出受影响前端、后端、数据、测试和兼容窗口。
- 发布记录必须反向列出包含的 REQ/TASK/TEST 和实际 SHA。

## 6. 变更记录

- v0.17.1（2026-10-11）：登记 PR #34 及固定 PR 提交 CI 的证据入口；完整需求验收仍为 0 done。
- v0.17.0（2026-10-11）：新增 API-038～043 映射，将 REQ-010/013 更新为 in_progress，登记 GAP 本地交付证据；完整需求验收仍为 0 done。
- v0.16.0（2026-10-09）：同步 PR #30/#31 合入 `main` `e1bf4ad` 和八项 CI，更新 REQ-006/012 的事务、PostgreSQL 与合成恢复证据；完整需求验收仍为 0 done，独立门禁继续开放。
- v0.15.2（2026-10-08）：核对 PR #28 合入 `main` `97dfb7b`、分支与主线七项 CI；REQ-006 的真实提供方与教学审核继续开放。
- v0.15.1（2026-10-08）：核对 PR #26 合入 `main` `f09bf26` 与合并后七项 CI；REQ-006/TASK-022 的计划提供方改为 DeepSeek，真实调用与独立验收仍开放。
- v0.15.0（2026-10-08）：同步 PR #27/#14 合入 `main` `fc1d486`、最终分支七项 CI、REQ-006/007/012 的实际证据及未完成门禁；完整需求验收仍为 0 done。
- v0.14.1（2026-10-07）：将 PR #25 已合入 `main` `a2ca330` 和合并后七项 CI 同步到矩阵基线；PR #14 与完整需求验收仍开放。
- v0.14.0（2026-10-07）：同步 `main` `71b3038`、PR #21/#22/#23/#24 合并、PR #14 TASK-026 提交及 PR #25 安全修复进展；15 项 REQ 完整验收仍为 0 done。
- v0.13.0（2026-10-06）：同步 PR #15/#16 合入后的 `main` SHA、PR #23/#21/#22/#14 状态及 REQ-014/015 离线案例边界；完整需求验收仍为 0 done。
- v0.12.0（2026-10-05）：同步 PR #17/#18/#20 合入后的 `main` SHA，更新 REQ-001/002/003/004/005/009/012 实现边界和剩余完整验收状态。
- v0.10.0（2026-10-04）：补录 PR #13 Web 依赖审计修复及四项 CI 通过证据；完整需求验收和独立审核继续待完成。
- v0.9.0（2026-10-04）：补录 PR #13 已提交但 Web CI 失败的事实；完整验收状态不因提交而改为 done。
- v0.8.0（2026-09-29）：将“所有行初始状态”改为建立时状态，避免与当前 `in_progress` 行冲突；TASK-001 评审包记录编号映射。
- v0.7.0（2026-09-29）：依据 PR #8 合入和 S2 阶段证据更新 REQ-004/012 的部分完成口径；补齐 REQ-004 六类算法后续任务映射，并修正 FLOW 计划覆盖分母为 11。
- v0.5.0（2026-09-17）：补录 TASK-004 PR #6 合入和负责人集成验证；REQ-003/005/006/007 后续实现仍由对应模块 Executor 负责。
- v0.6.0（2026-09-18）：补录 TASK-006～010 的算法/API 实现、测试覆盖和静态影响面；REQ-004 进入 Owner 集成评审，REQ-003/012 保持后续任务未完成边界。
- v0.4.0（2026-09-17）：补录 TASK-004 对 REQ-003/005/006/007 的影响面、契约测试、覆盖率和 in_review 证据。
- v0.3.0（2026-09-17）：将影响面检查字段统一为静态检查，并标注 S0 延后任务的计划状态。
- v0.2.0（2026-09-12）：增加 2027 年度证据边界、创新研究与六类算法覆盖的追踪链路。
- v0.1.0（2026-09-11）：建立 12 条需求的端到端计划映射和反向流程覆盖。
