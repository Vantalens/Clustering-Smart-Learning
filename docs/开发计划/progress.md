# 聚类智学——认知驱动的聚类算法智能教学与可视化实验平台项目进度

版本：v0.32.0
状态：PR #33 的 GAP-001～007 已由 Owner 合入 main 729fc7f；PR #34 已同步该主线并补齐 GAP-008～015 工程路径，未合并或发布；完整需求验收和独立签署仍待完成
适用年度：2027 年度四川大学大学生创新训练计划
最后更新：2026-10-11

## 当前交付入口（2026-10-11）

[PR #34 交付记录](../阶段报告/S6/GAP_PR_DELIVERY_2026-10-11.md)记录提交、CI 与审核状态；[提交前本地交付与证据索引](../阶段报告/S6/GAP_008_015_DELIVERY_2026-10-11.md)保留原始工作树快照，历史 Done 清单及固定 CI SHA 保持原样。已补版本化内容导入/撤回、学生双侧持久化挑战与服务端无辅助测评、跨实例预算及迟到用量、合成删除/保留期/恢复排除、HTTPS 候选编排、限流与观测、Worker 和上下文测试、评测器及证据归档工具。本地 PostgreSQL、API 与学习页支持右侧 Tutor 的当前帧问答，默认 Stub。

实际教师审核、解释评分、三条件研究实测、真实模型协议、真人跨设备、独立安全审核、代表性恢复和两次非作者复现继续开放；不能标记八个 GAP 正式验收完成或创建 RC。审核材料见[交接包](../阶段报告/S6/GAP_REVIEW_HANDOFF_2026-10-10.md)。用户明确要求交 PR 后已授权提交和推送；未合并或发布。

## Done

- 已形成平台架构设计、AI Tutor Harness 设计、历史 Word 计划案和五人团队分工方案。
- 已建立全生命周期开发计划 Markdown 文档包初稿。
- 已将 24 周内部研发估算、五人主责任线、六类算法分层范围和 50 条 Harness 评估基线写入计划。
- 已新增 2027 年度创新研究方案、课程与实验矩阵以及 12 类误概念、24 个对照案例的交付目标。
- 已将项目工作流收敛为 `main-only`；PR #4 源分支 `codex/main-only-cleanup` 的源提交为 `b615184`，基于 release 基线 `81ed4ab`，已合入 GitHub `main`，当前合并提交为 `090f978`。
- 已参考 CommercialCreditInvestigation 的协作策略，将项目任务分支统一为短生命周期 `agent/*`；改动通过 PR 和 CI 检查后由 Owner 合回 `main`，不设置 Reviewer 强制门禁，保留 `main` 的 CI 与基础保护，也不引入额外代码索引工具。
- 已完成最小 Web/API/Worker/公共契约骨架、精确前后端锁文件、环境模板、本地 Compose 配置和 main CI 草案。
- 已完成 S0 文档编号检查和静态影响面检查；相关实际命令与结果记录在 `docs/开发计划/S0_阶段报告_ENGINEERING_BASELINE.md`。
- 已完成项目文档上下文和定位审查；已修正过期依赖版本、Gate-1 旧证据描述，并明确目标架构、历史计划案与 S0 当前实现的边界。
- 项目 Owner 已于 2026-09-17 明确批准 Gate-1，通过范围为 TASK-004 公共 Schema 和 TASK-006 K-Means 确定性运行时；未验证证据仍保留为未完成。
- TASK-004 已在 PR #6 合入 `main`（合并提交 `7998a32`），完成公共实验帧、语义事件、Tutor 流事件、受控教学动作、共享金样例和双端契约测试；API 整体覆盖率 95.47%，契约核心覆盖率 96.07%。
- 项目 Owner 已将本周期实现范围明确扩大为 TASK-006～010；TASK-005 数据库与迁移继续保持 `todo`。
- TASK-006～009 已完成确定性 K-Means 领域运行时；输入规范化、random/K-Means++ 初始化、assign/update、距离事实、SSE、空簇重播种、收敛和最大迭代均有测试证据，算法核心覆盖率 97.93%。
- TASK-010 已完成内存实验 API：initialize、step、run、reset；实现版本冲突、幂等键、输入失败不落状态和进程内原子锁。
- S2 阶段 Python API 测试 33 项通过，整体覆盖率 97.17%；前端 lint、typecheck、Vitest 和 build 均通过。2026-09-29 在当前工作树复核 API 36 项、Web Vitest 6 项和文档编号检查均通过；这次未重算覆盖率。
- 已完成 Owner 当前任务审计，核对 K-Means 后端合入证据、分工边界与待签署项；见 [Owner 任务审计](../阶段报告/S2/OWNER_TASK_AUDIT_2026-09-29.md)。
- GitHub CLI 已在获准访问系统凭据的执行环境重新认证为 `Vantalens`；PR #10 创建前只读核验远端 `main` 为 `179c67c`，当时开放 Issue 和 PR 均为 0。普通受限执行环境仍无法读取 Windows 凭据库，不能把其“token invalid”提示当作账号认证失败。
- Owner 文档审计已通过 PR #10 合入 `main`（`805bc17`）；`api`、`web`、`docs` 和 `secret-scan` 四项 CI 均通过，合并时无评审留言或阻断项；短期分支已删除。此为文档交付证据，不替代 REV-001/REV-002 正式签署。
- TASK-004 已通过 PR #6 合入 `main`；TASK-006～010 已通过 PR #8 合入 `main`，阶段证据分别见 S1、S2 报告。
- 2026-10-03 已将本地联调提交 `ec55c3469b50e1c49c8dcfff09096fba9a5d295b` 推送到 `agent/task-005-persistence-auth` 并创建 [PR #13](https://github.com/Vantalens/Clustering-Smart-Learning/pull/13)。首个提交涉及 118 个文件。Owner 于 2026-10-04 将其合入 `main`，合并 SHA 为 `1461a49e8d83e71fefe6b7315be780dd9ae83370`；[合并后 main CI 运行 37200500694](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37200500694) 成功。合并不替代独立评审签署或发布候选验收。
- 2026-10-04 文档进度与分工报告已提交到 PR #13。Linux CI 暴露的谱聚类金样例浮点尾数差异已由 `6bd026b` 修正。获用户明确批准后，Web 依赖审计修复提交 `c19f26e` 更新 Next.js 和 `brace-expansion` 并移除引入无修复版 `braces` 的 Next ESLint 预设；本地 `pnpm audit` 无已知告警。[CI 运行 37199964002](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37199964002) 的 `api`、`web`、`docs`、`secret-scan` 全部通过。
- PR #19 于 2026-10-05 合入 `main`，合并提交 `f385b68`；[main CI 运行 37281622064](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37281622064) 成功。该 PR 降低层次聚类 500 点运行中的堆条目增长，输入和完整帧与原始算法保持一致；候选 P95 和独立算法复核仍未完成。
- PR #17 于 2026-10-05 合入 `main`，合并提交 `bc67f9e`；[最终 CI 运行 37311463005](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37311463005) 五项全绿，PostgreSQL 集成测试 9 passed；DSN 路由参数保护修复随最终分支验证并合入，带数据恢复与 RTO/RPO 仍未验收。
- PR #20 于 2026-10-05 合入 `main`，合并提交 `0e0d0d3`；[最终 CI 运行 37311951506](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37311951506) 五项全绿，PostgreSQL 集成测试 9 passed。学习证据与复习投影已进入主线；课程节点/评分来源审核和完整教学效果仍待验收。
- PR #18 于 2026-10-05 合入 `main`，合并提交 `34b1d9d`；[CI 运行 37317011825](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37317011825) 七项全绿：内存 Edge 7 passed、1 skipped，PostgreSQL 浏览器 1 passed；dev 进程树 6 项测试通过。隐藏页时长、候选 HTTPS、带数据恢复和 P95 仍是独立门禁。
- PR #15 已于 2026-10-05 合入 `main`，提交 `12ff28f`，记录当时的进度与任务映射。PR #16 于 2026-10-06 合入 `main`，合并提交 `3f9ff68`；[main CI 37446146229](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37446146229) 七项全绿。24 个合成案例目前只供离线程序核验，全部 `pending_review`，不代表教师审核或学生路径可用。
- PR #21/#23/#22 已于 2026-10-06 合入 `main`：分别修正算法收敛语义、跨算法共享 `k` 的审核清单和工作台下拉框样式。PR #24 合入当日进度快照。当时 `main` 为 `71b3038`，[main CI 37455147017](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37455147017) 七项成功；这些修复不替代算法、教学与候选环境的独立验收。
- PR #25 已于 2026-10-07 合入 `main`（`a2ca330`）；[main CI 37568910276](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37568910276) 七项成功，修复 sharp 传递依赖公告。
- PR #27 已于 2026-10-08 合入 `main`（`dfb11ac`），将 Next.js 限定升级至 16.3.8；[最终分支 CI 37707648810](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37707648810) 七项成功，Web 审计无已知漏洞。
- PR #14 已于 2026-10-08 合入 `main`（`fc1d486`）；[最终分支 CI 37708714575](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37708714575) 七项成功，API 198 passed/4 skipped、覆盖率 93.43%，PostgreSQL 10 passed、持久化浏览器 2 passed（自动高亮 TEST-013 仅占其中 1 项）、Web 31 passed。合成 Tutor Harness 50/50；教学审核、真实 Provider 与候选验收未完成。
- PR #26 已于 2026-10-08 合入 `main`（`f09bf26`）；[合并后 main CI 37741490707](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37741490707) 七项成功。
- PR #28 已于 2026-10-08 合入 `main`（`97dfb7b`）；[最终分支 CI 37774865360](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37774865360) 与 [合并后 main CI 37776026288](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37776026288) 均七项成功。Codex 代码评审完成且无未解决线程；Copilot 因配额未执行评审。该 PR 只完成 DeepSeek 方向和本地合成适配，默认仍为 Stub，不代表真实供应商、隐私或教学验收。
- PR #30 已合入 `main`（`5a9bc1d`）；[合并后 CI 37779892365](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37779892365) 八项成功。一次性 PostgreSQL 17 合成库完成带数据备份、迁移往返和恢复，核验 19 张表；TEST-021 的候选容量、RTO/RPO 与非作者验收仍开放。
- PR #31 已于 2026-10-09 合入 `main`（`e1bf4ad5296a7081ff404890120ac5a16c4cce2d`）；[最终分支 CI 37897813196](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37897813196) 和 [合并后 main CI 37898169770](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37898169770) 均八项成功。Tutor 外呼移出数据库事务，新增认领/停止/过期恢复与 `0006` 迁移；API 237 passed/6 skipped、覆盖率 93.22%，独立 PostgreSQL 12 passed，内存浏览器 8 passed/1 skipped、持久化浏览器 2 passed，Web 31 passed。恢复核验 19 张表，主线审计工件已上传。Codex 完成实现提交评审且无未解决线程，独立签署仍开放。

## In Progress

- GAP-001 已统一 API/Observer 数据库版本门禁；GAP-002 已让 Tutor HTTP 请求强制携带并校验时间轴当前可见 `frameId`，支持不可变历史帧提问并阻止草稿提问；GAP-003 已建立六算法到目录知识节点的唯一映射，让检索按冻结实验算法隔离，缺少审核内容时不跨算法回退。当前仅有本地定向证据：GAP-001 17 passed，GAP-002 Tutor 51 passed、Web 定向 4 passed、生产构建通过，GAP-003 Tutor 59 passed（含新增六算法映射与空检索降级用例）；真实 PostgreSQL、HTTP TestClient、浏览器时间轴 E2E、CI、提交、PR 和 Owner 验收仍未完成。阶段证据见 [GAP-001](../阶段报告/S7/GAP-001_OBSERVER_MIGRATION_GATE_2026-10-10.md)、[GAP-002](../阶段报告/S7/GAP-002_TUTOR_VISIBLE_FRAME_2026-10-10.md)及 [GAP-003](../阶段报告/S7/GAP-003_TUTOR_ALGORITHM_KNOWLEDGE_ISOLATION_2026-10-10.md)。
- GAP-004 已贯通首条 `program_verified` K-Means 评估路径：预测提交后服务端运行固定实验，解释按不可变第一次分配帧核验，两类证据与掌握投影同事务提交，学习首页可进入挑战、复习和立即再测。学习模块定向 18 passed、覆盖率 89.84%，Web 客户端 5 passed、类型检查/Lint/生产构建通过；真实 PostgreSQL、HTTP/浏览器 E2E、教师内容审核、CI、提交、PR 和 Owner 验收仍未完成，因此不将其表述为正式课程闭环。阶段证据见 [GAP-004](../阶段报告/S7/GAP-004_LEARNING_EVIDENCE_PATH_2026-10-10.md)。
- GAP-005 已恢复最近服务端实验算法及五类非 K-Means 的非默认参数，并将历史快照显示与本机未提交草稿分离；无草稿时“编辑新草稿”复制服务端快照，有草稿时继续原草稿。Web 全量 38 passed、类型检查与变更文件 ESLint 通过；`TEST-009/028` 双隔离浏览器用例已编写并可发现，但真实 PostgreSQL 浏览器执行、CI、提交、PR 和 Owner 验收仍未完成。阶段证据见 [GAP-005](../阶段报告/S7/GAP-005_ALGORITHM_SESSION_RECOVERY_2026-10-11.md)。
- GAP-006 已将同步算法、实验 Store、SQLAlchemy 与就绪探测所在路由切换到 FastAPI 同步线程池调度，存活检查继续保持轻量异步；路由调度 2 passed、Ruff 通过。候选 PostgreSQL 并发、500 点、长历史和健康接口 P95 尚未执行。阶段证据见 [GAP-006](../阶段报告/S7/GAP-006_EVENT_LOOP_ISOLATION_2026-10-11.md)。
- GAP-007 已让教学动作携带并双端校验实验 ID、版本和帧 ID，自动执行、确认前后及工作台执行器均拒绝跨视图迟到动作；Python 契约 15 passed、Tutor 59 passed、Web 40 passed，迟到动作 PostgreSQL 浏览器用例已编写并可发现但尚未执行。阶段证据见 [GAP-007](../阶段报告/S7/GAP-007_TEACHING_ACTION_IDENTITY_2026-10-11.md)。
- TASK-022 已随 PR #28/31 进入 `main`，唯一计划外部模型提供方为 DeepSeek，默认 Stub；事务外请求、数据库生成认领、停止与过期恢复已验证，迁移链为 `0006`。最新主线 API **237 passed、6 skipped，覆盖率 93.22%**，一次性 PostgreSQL **12 passed**，分支与主线八项 CI 成功。真实账号、外部数据处理审核、跨进程及重启后预算、停止后计费用量审计和独立教学验收仍缺；见 [事务阶段记录](../阶段报告/S6/TASK-022_TUTOR_TRANSACTION_2026-10-08.md)及 [当前进度与任务拆分](../阶段报告/S6/PROJECT_PROGRESS_WORKPACKAGES_2026-10-09.md)。
- PR #13 已在 `main` 交付账号与 Cookie/CSRF、会话/事件/回放、Alembic 迁移、实验事务与六算法 API、K-Means 和五算法前端工作台、最近实验恢复以及离线语义事件队列。Tutor Stub 已增加会话、冻结帧、审核片段过滤、SSE 续传、停止/重生成、非 Stub 输出降级与受控动作确认卡；外部提供方现按 ADR-015 选择 DeepSeek，默认仍为 Stub，未接入真实账号。研究模块新增默认关闭的授权、撤回、删除请求登记和仅限 `.invalid` 合成账号的伪名导出。Observer 新增同实验语义事件窗口、Worker 批处理、勿扰/版本/频率门控和默认关闭的 Web 提示。合并前 SQLite 隔离测试与内存模式下 API 114 项、Web 27 项通过，覆盖率 91.53%；迁移版本为 0004。这些是开发者本地证据，不代表 PostgreSQL 候选验收。
- TASK-031 已随 PR #20 合入 `main`（`0e0d0d3`），提供本人学习证据与复习投影；当前规则限于内部核验数据，课程节点、评分来源和教育效果仍待独立审核。真实 PostgreSQL CI 已通过，但不替代带数据恢复或学习者验收。详见 [TASK-031 阶段报告](../阶段报告/S6/TASK-031_LEARNING_EVIDENCE_2026-10-04.md)。
- `agent/task-011-kmeans-workbench`、`agent/task-044-density-hierarchy`、`agent/task-045-key-stage-algorithms` 仍保留独立源工作树供分模块审查。PR #13 的首个宽范围提交虽已合并，非作者模块审核及移除 Next 专用 lint 预设的覆盖影响仍需补录；不能追认作已签署。
- 三种关键阶段算法的 Python 输出与 TypeScript 守卫使用冻结合成金样例；DBSCAN 和层次聚类有完整逐步帧。Tutor 在持久化模式使用当前帧事实、受限历史锚点、审核片段过滤与 Stub；24 个离线案例虽已进入主线，教师审核与学生路径尚未完成。PR #14 的合成 Harness 50/50 及最终七项 CI 已通过，人工教学量表、真实研究审批和无辅助测评仍未完成，故六算法教学闭环仍为在开发中。
- REV-001 需求评审：Owner 草案 92/100，有条件通过；卢欣悦独立复核、正式签署和 2027 年度申报依据核验仍待补录。
- REV-002 技术评审：Owner 草案 90/100，有条件通过；卢欣悦独立复核和正式签署仍待补录。
- TASK-001 文档评审包、冲突清单和编号注册表已整理，状态为 `in_review`；见 [TASK-001 评审包](../阶段报告/S2/TASK-001_DOCUMENT_REVIEW_PACK.md)。正式独立评审签署仍待补录。S2 已完成隔离临时目录双次回归，但 TEST-022 要求的非作者、30 分钟内复现尚待卢欣悦验收。
- TASK-002/TASK-003：工程入口和本地检查基线已实现，已作为 Gate-1 放行依据之一。

## Next

1. 先用 Stub/模拟 DeepSeek 完成跨进程及重启后共享测试预算、停止后外呼用量审计；外部数据处理与独立启用条件确认后，才使用批准的测试账号验证真实协议、成本和教学量表。事务外请求已随 PR #31 完成，候选环境继续 Stub。
2. 在批准的候选环境补 HTTPS/同源代理、限流、断网并发和跨设备故障证据；在代表性合成容量下补带数据恢复、迁移回滚和 RTO/RPO，并测六算法及画布的 500 点 P95。一次性 PostgreSQL 合成 CI 子集已通过，完整候选验收仍开放。
3. 安排 24 个案例逐例教育审核和非作者算法复核，推进已审核版本的双侧持久化学生路径，再开发挑战与无辅助测评；Observer 和研究删除闭环分别形成小 PR。具体边界、建议分工与完成条件见 [2026-10-09 进度与任务拆分](../阶段报告/S6/PROJECT_PROGRESS_WORKPACKAGES_2026-10-09.md)。
4. 补 PR #13 宽范围变更的非作者模块审核，汇总同一候选 SHA 的 31 项 TEST、REV-001/002 和 TEST-022；正式签署与候选验收完成后再创建 RC Tag。

## Blockers

- 一次性 PostgreSQL CI 已验证迁移、事务、Tutor 并发/停止与合成带数据备份恢复；候选容量下的备份回滚、RTO/RPO、保存与加密策略尚未验收。浏览器 CI 通过受测工作台路径，跨浏览器视觉与真实跨设备网络仍待验收。
- PR #13 的 Web 依赖审计阻断已按获批的具体变更修复，四项 PR CI 与合并后 main CI 已通过。迁移代码已合入，但尚未在真实 PostgreSQL 候选环境执行或部署；移除 Next ESLint 预设带来的专用规则覆盖变化需独立复核。
- Gate-1 已放行；TASK-006～010 的本周期扩展范围已记录，隔离目录双次回归和 Docker API 验证已有 S2 证据；REV-001/REV-002 正式签署和 TEST-022 非作者计时验收仍未补录，继续阻止后续发布门禁。
- PR #25/#27/#14/#26/#28/#30/#31 已合入 `main`，#31 合并后八项 CI 成功；这些开发证据不代替 REV-001/002、TEST-022、候选环境和教育验收。
- DeepSeek 测试账号、配额、成本预算和外部数据处理条件尚无验证记录；默认 Stub，真实调用继续关闭。
- 研究保存期限、可招募样本数、导师研究支持和适用学校审批尚待试用前确认。
- 四川大学 2027 年申报日期、项目类别、评审权重、答辩形式和结题要求尚待正式通知。

## Known Issues

- 前端和后端锁文件已生成并在本机执行冻结安装；历史审计结果不代表当前依赖状态。PR #25 修复 sharp 公告，PR #27 升级 Next.js 16.3.8 处理 [GHSA-cjq9-62q9-8jv4](https://github.com/advisories/GHSA-cjq9-62q9-8jv4)；PR #14 最终 Web CI 审计无已知漏洞。pytest 已按 Owner 确认升级至 9.0.3；后续新公告仍须按最终锁文件持续审计。
- 当前项目采用 `main-only` 分支模型；K-Means 阶段通过 PR #8 合入（`06f6c28`），Owner 文档审计通过 PR #10 合入（`805bc17`），两条任务分支均已删除；PR #8 的实现提交为 `c6e26ca`，review 修复为 `7c05f6a`。
- 浏览器真实路由、API 健康接口和 Worker 启动入口已在本机验证；隔离临时目录已连续复现两次，尚未执行真正独立机器复现。
- API 覆盖率在固定 `main` `e1bf4ad` 的 CI 实测为 93.22%；候选 500 点 P95、可用性、RTO/RPO 和教学效果仍缺相应验收证据。
- Docker Compose 配置可解析；已完成 API 镜像构建及真实容器 HTTP 验证（健康检查、成功闭环、422、404、409），验证后已关闭容器。
- Vitest native config loader 和 FastAPI TestClient 产生现有弃用类警告，均为非阻断项；本任务不通过依赖或配置扩展顺带处理。

## 阶段证据索引

| 阶段 | 报告路径 | 状态 |
|---|---|---|
| S0 基线 | `docs/开发计划/S0_阶段报告_ENGINEERING_BASELINE.md` | Gate-1 已通过；遗留审计项待补 |
| S1 | `docs/阶段报告/S1/TASK-004_PUBLIC_SCHEMA.md` | TASK-004 done；PR #6 已合入 |
| S2 | `docs/阶段报告/S2/TASK-006_010_ALGORITHM_API.md` | TASK-006～010 done；PR #8 已合入 `main` |
| S3 | `docs/阶段报告/S3/` | K-Means 工作台与浏览器基线已随 PR #13/#18 入主线；候选视觉、隐藏页与跨设备验收待完成 |
| S4 | `docs/阶段报告/S4/` | DBSCAN/层次算法本地实现；教育评审待完成 |
| S5 联调 | `docs/阶段报告/S5/LOCAL_INTEGRATION_2026-10-03.md` | 本地合成数据验证；候选门禁未通过 |
| S5 研究与观察 | `docs/阶段报告/S5/RESEARCH_OBSERVER_2026-10-03.md` | 默认关闭、合成验证；教学/隐私/候选门禁未通过 |
| S5 GitHub 交付与分工 | `docs/阶段报告/S5/GITHUB_PROGRESS_AND_WORKPACKAGES_2026-10-04.md` | PR #13 合并前快照；后于 2026-10-04 合入，独立评审/候选门禁未通过 |
| S6 TASK-031 学习证据 | `docs/阶段报告/S6/TASK-031_LEARNING_EVIDENCE_2026-10-04.md` | PR #20 已合入；PostgreSQL 集成通过，课程/评分来源与教育验收待完成 |
| S6 GitHub 合并计划 | `docs/阶段报告/S6/PROJECT_PROGRESS_WORKPACKAGES_2026-10-04.md` | 2026-10-05 历史快照；当时 PR #14/#16 尚开放 |
| S6 当前进度与拆分 | `docs/阶段报告/S6/PROJECT_PROGRESS_WORKPACKAGES_2026-10-06.md` | PR #16 已合并、PR #23/#21/#22/#14 开放；独立验收与候选门禁待完成 |
| S6 2026-10-07 进度与拆分 | `docs/阶段报告/S6/PROJECT_PROGRESS_WORKPACKAGES_2026-10-07.md` | `main` 已含 PR #25；PR #14 与独立验收仍开放 |
| S6 2026-10-08 进度与拆分 | `docs/阶段报告/S6/PROJECT_PROGRESS_WORKPACKAGES_2026-10-08.md` | `main` 已含 PR #25/#27/#14；完整需求及独立验收仍开放 |
| S6 TASK-022 DeepSeek | `docs/阶段报告/S6/TASK-022_DEEPSEEK_PROVIDER_2026-10-08.md` | 本地合成适配验证；真实供应商、候选与独立验收仍开放 |
| S6 DeepSeek 合并后进度与拆分 | `docs/阶段报告/S6/PROJECT_PROGRESS_WORKPACKAGES_2026-10-08_DEEPSEEK.md` | PR #28 已合并，分支和主线七项 CI 成功；完整验收仍开放 |
| S6 TASK-038 合成恢复 | `docs/阶段报告/S6/TASK-038_POSTGRES_RECOVERY_DRILL_2026-10-07.md` | PR #30 已合并；主线八项 CI 成功，候选 RTO/RPO 与独立复核待完成 |
| S6 TASK-022 事务边界 | `docs/阶段报告/S6/TASK-022_TUTOR_TRANSACTION_2026-10-08.md` | PR #31 已合并；主线八项 CI、PostgreSQL 12 项与恢复 19 表通过，共享预算和独立验收待完成 |
| S6 2026-10-09 进度与拆分 | `docs/阶段报告/S6/PROJECT_PROGRESS_WORKPACKAGES_2026-10-09.md` | 固定 `main` `e1bf4ad`；更新预算、候选质量和学生路径任务包，完整验收仍开放 |
| S7 GAP-001 数据库版本门禁 | `docs/阶段报告/S7/GAP-001_OBSERVER_MIGRATION_GATE_2026-10-10.md` | 本地实现与定向验证完成，待提交、CI 和 Owner 验收 |
| S7 GAP-002 Tutor 可见帧 | `docs/阶段报告/S7/GAP-002_TUTOR_VISIBLE_FRAME_2026-10-10.md` | 本地实现与定向验证完成，待浏览器/PostgreSQL CI 和 Owner 验收 |
| S7 GAP-003 Tutor 算法知识隔离 | `docs/阶段报告/S7/GAP-003_TUTOR_ALGORITHM_KNOWLEDGE_ISOLATION_2026-10-10.md` | 本地实现与 Tutor 定向验证完成，待 PostgreSQL/CI、教学内容审核和 Owner 验收 |
| S7 GAP-004 学习证据路径 | `docs/阶段报告/S7/GAP-004_LEARNING_EVIDENCE_PATH_2026-10-10.md` | 程序核验路径与本地定向验证完成，待教师审核、真实 PostgreSQL/浏览器 E2E、CI 和 Owner 验收 |
| S7 GAP-005 算法会话恢复 | `docs/阶段报告/S7/GAP-005_ALGORITHM_SESSION_RECOVERY_2026-10-11.md` | 本地实现、单元验证与跨浏览器用例编写完成，待真实 PostgreSQL 浏览器执行、CI 和 Owner 验收 |
| S7 GAP-006 事件循环隔离 | `docs/阶段报告/S7/GAP-006_EVENT_LOOP_ISOLATION_2026-10-11.md` | 本地实现与路由调度验证完成，待候选 PostgreSQL 并发/P95、CI 和 Owner 验收 |
| S7 GAP-007 教学动作身份 | `docs/阶段报告/S7/GAP-007_TEACHING_ACTION_IDENTITY_2026-10-11.md` | 双端完整锚点与定向验证完成，待真实 PostgreSQL 浏览器执行、CI 和 Owner 验收 |

## 变更记录

- v0.32.0（2026-10-11）：同步主线完成；匿名限流改为有界到期进程内计数、账号共享限流保持；播放自然完成解除 Tutor 确认阻断，增加浏览器回归，保留正式验收门禁。
- v0.31.0（2026-10-11）：整合 main 729fc7f 与 PR #34；保持主线 0007 不变，后续采用 0008；保留原有用户文件、独立人工门禁和历史证据。

- v0.27.0（2026-10-11）：按用户交 PR 授权登记 PR #34、提交清单及首次固定提交的 CI，保留提交前归档和独立门禁。
- v0.26.0（2026-10-11）：增加本轮 GAP 工程交付入口和当前未提交工作树边界，保留主线 CI 与历史阶段证据；人工与正式候选门禁不自动完成。
- v0.30.0（2026-10-11）：记录 GAP-006 同步阻塞路径线程池隔离及 GAP-007 教学动作完整身份锚定；候选性能与真实 PostgreSQL 浏览器门禁保持开放。
- v0.29.0（2026-10-11）：记录 GAP-005 最近算法、服务端非默认参数与本机未提交草稿的分层恢复，以及尚未执行的 PostgreSQL 跨浏览器验收门禁。
- v0.28.0（2026-10-10）：记录 GAP-004 程序核验预测—实验—解释—证据—复习—再测路径、`0007` 迁移和本地证据；不追认教师审核或正式课程闭环验收。
- v0.27.0（2026-10-10）：记录 GAP-003 六算法知识节点映射、冻结实验算法检索隔离及无审核内容时禁止跨算法回退的本地证据；不追认教学审核、CI 或完整验收。
- v0.26.0（2026-10-10）：记录本地 GAP-001/002 修复、精确可见帧契约、定向验证与尚未完成的 CI/浏览器/PostgreSQL 门禁；不追认合并或完整验收。
- v0.25.0（2026-10-09）：同步 PR #30/#31 合入及固定主线八项 CI，记录合成恢复与 Tutor 事务外调用证据，更新共享预算、候选质量和学生路径任务拆分；完整需求与独立验收未追认。
- v0.24.0（2026-10-08）：核对 PR #28 合入 `main` `97dfb7b`、分支与合并后主线七项 CI；更新 DeepSeek 后续门禁和任务拆分，完整需求与独立验收未追认。
- v0.23.0（2026-10-08）：核对 PR #26 合入 `main` `f09bf26` 与七项主线 CI；将计划外部提供方改为 DeepSeek 并保持 Stub 默认，真实供应商与独立门禁不追认。
- v0.22.0（2026-10-08）：同步 PR #27/#14 合入 `main` `fc1d486`、最终分支七项 CI 与 Tutor 50/50 自动证据；新增当前任务拆分，保留教育、恢复、研究和 RC 门禁。
- v0.21.1（2026-10-07）：同步 PR #25 合入 `main` `a2ca330` 和合并后七项 CI；PR #14 与独立验收仍开放。
- v0.21.0（2026-10-07）：同步 `main` `71b3038`、PR #21/#22/#23/#24 合并、PR #14 TASK-026 提交及 PR #25 sharp 安全修复状态；完整需求验收仍为 0 done。
- v0.20.0（2026-10-06）：同步 PR #15/#16 合入 `main` `3f9ff68`、PR #23/#21/#22/#14 当前状态与新 S6 任务拆分；15 项 REQ 完整验收状态不因 CI 通过而改为 done。
- v0.19.0（2026-10-05）：同步 PR #17/#20/#18 合入后的 `main` `34b1d9d`；更新当前开放 PR、需求状态和 S6 验收门禁。
- v0.17.0（2026-10-04）：记录获批的 Web 依赖安全修复、`pnpm audit` 无已知告警与 PR #13 四项 CI 全绿；非作者审核和候选验收仍待完成。
- v0.16.0（2026-10-04）：记录 PR #13 提交、跨平台 API 金样例修正、Web 依赖审计阻断、CI/评审真实状态与下一轮任务分工；不将 PR 创建视为合并或验收。
- v0.15.0（2026-10-03）：记录合成研究授权/导出和默认关闭的主动观察；API 114/Web 27、本地迁移 0004、构建检查通过；独立验收与 PostgreSQL 证据仍缺。
- v0.14.0（2026-10-03）：记录 Tutor Stub、SSE、受控动作和本地 99/23 回归及空 SQLite 迁移探针；独立验收门禁保持未通过。
- v0.13.0（2026-10-03）：记录本地账号/持久化、六算法、双端工作台联调与验证边界；不将未提交代码或 SQLite 测试视为发布候选验收。
- v0.12.0（2026-09-29）：补录 PR #10 四项 CI 通过、合并 SHA 和分支清理；将认证与 PR 交付从当前阻断项移出。
- v0.11.0（2026-09-29）：记录 GitHub CLI 在获准环境认证成功、远端只读核验，以及普通受限环境的系统凭据访问边界；推送和 PR 仍未执行。
- v0.10.0（2026-09-29）：补齐 TASK-001 文档评审包、冲突清单和编号注册表，进入独立复核阶段；不将 Owner 整理视为正式签署。
- v0.9.0（2026-09-29）：补录 Owner 任务审计与本地复核，去除 Next 重复项，区分 S2 隔离目录验证和 TEST-022 非作者计时验收；记录远端核验限制。
- v0.8.0（2026-09-18）：记录 PR #8 合入 `main`、review 修复、CI 通过和任务分支删除；REV-001/REV-002 正式签署仍待补录。
- v0.7.0（2026-09-18）：记录 TASK-006～010 本地实现、算法/API 测试证据、内存边界和待 Owner 集成评审状态；TASK-005 继续延后。
- v0.6.0（2026-09-17）：补充 REV-001/REV-002 Owner 评分草案；正式 Reviewer 签署、干净环境复现和 Gate-2/Gate-3 仍保持未完成。
- v0.5.0（2026-09-17）：记录 TASK-004 PR #6 合入和负责人集成验证；后续算法、后端和前端任务仍按 RACI 由对应 Executor 推进。
- v0.4.0（2026-09-17）：记录 TASK-004 公共 Schema 本地实现、双端测试、覆盖率、代码审核和待确认 Git 操作。
- v0.3.2（2026-09-17）：补录 PR #4、远端 main 合并和当前 Git 状态，清除“未提交/未推送”的旧描述。
- v0.3.1（2026-09-17）：记录 Owner 批准 Gate-1，并开放 TASK-004/TASK-006 开发入口。
- v0.3.0（2026-09-17）：补充本地 S0 工程证据、文档上下文审查和遗留审计项。
- v0.2.0（2026-09-12）：更新为 2027 年度申报研发边界，记录六类算法和创新机制的待实现状态。
- v0.1.0（2026-09-11）：初始化项目事实、当前阻塞和下一步。
