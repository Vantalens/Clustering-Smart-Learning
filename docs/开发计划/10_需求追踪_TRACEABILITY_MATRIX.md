# 聚类智学——认知驱动的聚类算法智能教学与可视化实验平台需求追踪矩阵

版本：v0.8.0
状态：TASK-006～010 已合入 `main`；REQ-004 六类算法范围仍在实施中
适用年度：2027 年度四川大学大学生创新训练计划
Owner：卢欣悦
Reviewer：尧望

## 1. 使用规则

本矩阵建立 `REQ → FLOW → TASK → API/COMPONENT → TEST → REL` 计划链路。计划覆盖率表示“是否已有计划映射”，不表示实现或测试已经完成。各行建立时为 `todo`，后续状态以该行实际证据为准。

- REQ、FLOW、TASK、API、TEST、REL 和风险编号不得复用；新增 2027 年度申报边界与创新研究项必须保持可追踪。
- 状态只允许 `todo`、`in_progress`、`in_review`、`done`、`blocked`。
- TASK 进入 `in_progress` 前补充 `rg` 与静态调用关系检查；进入 `in_review` 前补充实际 Review、Issue、覆盖率和证据。
- 计划路径不能作为完成证据；只有实际命令、报告、截图、日志、SHA 或签署记录可填入证据字段。

## 2. 正向追踪矩阵

| REQ | FLOW | TASK | API/组件 | TEST | REL | 主模块 | Reviewer | Impact/Static Check | Review/Issue/Coverage | 状态 |
|---|---|---|---|---|---|---|---|---|---|---|
| REQ-001 | FLOW-001 | TASK-005,014,015 | API-001–004；auth pages/guards | TEST-001,002 | REL-002 | auth | 尧望 | 待静态检查 | 待实际记录 | todo |
| REQ-002 | FLOW-002,007 | TASK-015,020,033 | API-005,006；learning map | TEST-003,017 | REL-002,005 | learning | 卢欣悦 | 待静态检查 | 待实际记录 | todo |
| REQ-003 | FLOW-003 | TASK-004,010–013 | API-013–017；canvas/controls/metrics/timeline | TEST-005,006 | REL-001 | frontend/experiments | 尧望 | TASK-004、TASK-010 已检查 contracts/API/algorithm 调用边界 | TASK-004 双端契约通过；TASK-010 API 测试通过；前端工作台 TASK-011～013 待完成 | in_progress |
| REQ-004 | FLOW-003 | TASK-006–010；六类扩展见 TASK-042、044、045 | API-013–017；algorithm engine | TEST-004–006、025、027、028 | REL-001 | algorithm | 尧望 | 已检查 algorithm、experiments、contracts、Docker 依赖方向 | K-Means TASK-006～010 已经 PR #8 合入；算法核心 97.93% 为该阶段证据；DBSCAN、层次聚类、GMM、谱聚类、模糊 C-Means 的生产运行时仍待交付 | in_progress |
| REQ-005 | FLOW-002,003,006 | TASK-004,005,016–020 | API-007–012,018,019；event collector/replay | TEST-007–009 | REL-002 | sessions/events | 尧望 | TASK-004 已检查 LearningEvent 数据和隐私边界 | TASK-004 双端契约测试通过；核心覆盖率 96.07%；PR #6 已合入；事件与持久化任务待完成 | todo |
| REQ-006 | FLOW-004 | TASK-004,021–026 | API-018–023；Tutor/knowledge/LLMProvider | TEST-010–012 | REL-003 | tutor | 尧望 | TASK-004 已检查 Tutor SSE 判别联合边界 | TASK-004 双端契约测试通过；核心覆盖率 96.07%；PR #6 已合入；Tutor 任务待完成 | todo |
| REQ-007 | FLOW-004,005 | TASK-004,024,027 | API-021,024,025；action executor/card | TEST-013 | REL-003 | actions | 尧望 | TASK-004 已检查动作白名单和确认权限 | TASK-004 双端契约测试通过；核心覆盖率 96.07%；PR #6 已合入；动作执行任务待完成 | todo |
| REQ-008 | FLOW-005 | TASK-017,028–030 | API-011,012；observer/policy | TEST-014,015 | REL-005 | observer/policy | 尧望 | 待静态检查 | 待实际记录 | todo |
| REQ-009 | FLOW-007 | TASK-005,024,031 | API-005,006；evidence/mastery/review | TEST-016 | REL-005 | evidence/learning | 刘可欣 | 待静态检查 | 待实际记录 | todo |
| REQ-010 | FLOW-007 | TASK-033,034 | API-017；challenge/prediction/reflection | TEST-017 | REL-005 | challenge | 尧望 | 待静态检查 | 待实际记录 | todo |
| REQ-011 | FLOW-008 | TASK-005,035,036 | API-026–028；research export CLI | TEST-018,019 | REL-005 | research | 卢欣悦 | 待静态检查 | 待实际记录 | todo |
| REQ-012 | FLOW-009 | TASK-002,003,022,025,032,037–040 | 全部 API 通用协议；infra/audit/fallback | TEST-020–023 | REL-001–005 | infra/quality | 卢欣悦 | TASK-010 已检查内存模式、锁、版本冲突、幂等和生产 NumPy 依赖 | API 测试、Docker API HTTP 与隔离目录双次回归已有 S2 证据；TEST-022 的非作者计时验收、故障降级、恢复和完整质量任务仍待完成 | in_progress |
| REQ-013 | FLOW-010 | TASK-001,041,047,048 | 年度来源登记、容量表、申报证据包 | TEST-024,030,031 | REL-005 | research/docs | 卢欣悦 | 待静态检查 | 待实际记录 | todo |
| REQ-014 | FLOW-003,004,007 | TASK-042–046 | DiagnosticEvidence、ContrastExperiment、算法事实校验 | TEST-025–029,031 | REL-003–005 | algorithm/tutor | 刘可欣 | 待静态检查 | 待实际记录 | todo |
| REQ-015 | FLOW-003,007 | TASK-042,044–048 | 六类算法能力矩阵、TransferAssessment、测评模式 | TEST-025,027–031 | REL-003–005 | curriculum/research | 刘可欣 | 待静态检查 | 待实际记录 | todo |

## 3. 流程反向覆盖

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

- v0.8.0（2026-09-29）：将“所有行初始状态”改为建立时状态，避免与当前 `in_progress` 行冲突；TASK-001 评审包记录编号映射。
- v0.7.0（2026-09-29）：依据 PR #8 合入和 S2 阶段证据更新 REQ-004/012 的部分完成口径；补齐 REQ-004 六类算法后续任务映射，并修正 FLOW 计划覆盖分母为 11。
- v0.5.0（2026-09-17）：补录 TASK-004 PR #6 合入和负责人集成验证；REQ-003/005/006/007 后续实现仍由对应模块 Executor 负责。
- v0.6.0（2026-09-18）：补录 TASK-006～010 的算法/API 实现、测试覆盖和静态影响面；REQ-004 进入 Owner 集成评审，REQ-003/012 保持后续任务未完成边界。
- v0.4.0（2026-09-17）：补录 TASK-004 对 REQ-003/005/006/007 的影响面、契约测试、覆盖率和 in_review 证据。
- v0.3.0（2026-09-17）：将影响面检查字段统一为静态检查，并标注 S0 延后任务的计划状态。
- v0.2.0（2026-09-12）：增加 2027 年度证据边界、创新研究与六类算法覆盖的追踪链路。
- v0.1.0（2026-09-11）：建立 12 条需求的端到端计划映射和反向流程覆盖。
