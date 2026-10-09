# TASK-022：Tutor 外部调用移出数据库事务

状态：实现提交的本地合成验证与八项 PR CI 已通过；GitHub 代码评审仍在运行，独立与候选验收待完成。日期：2026-10-08，复核更新于 2026-10-09。基线：`main` `5a9bc1d14dafc430a4024e248e5c6492a666df78`。关联 REQ-006/012、TASK-022/038、TEST-012/020、ADR-015/016。

## 边界与实现

影响面检查使用 `rg` 核对 Tutor Service/Router、`tutor_turns` Schema、迁移链、Harness、持久化浏览器及恢复 CI。`GET /tutor/turns/{id}/stream` 原先在回合行锁事务中调用 Provider；现在分成认领、事务外调用和校验保存三个阶段。回合使用数据库认领 UUID 与起始时间，重复续传等待同一结果；停止撤销认领并写取消事件；迟到供应商结果不得覆盖停止或新的认领。35 秒未完成的认领由下一次续传以 Stub 完成，不再发起第二次外部请求。超过 37 秒等待上限返回可重试 `TURN_IN_PROGRESS`（409），保留原回合和 SSE 序号。

生成前只读已审核片段与本人冻结帧；落库前重新核验审核集合及实验版本。片段被撤销或改写则降级，旧片段不进入回答或引用。`0006` 迁移增补处理中状态和认领字段，启动所需迁移版本同步升级；恢复演练继续覆盖从 `0004` 的合成带数据备份、升级、降级与还原，并投影旧列核验新增列前的数据。Harness 改按准备、调用、落库三个阶段运行。

## 当前验证证据

| 检查 | 结果 | 边界 |
|---|---|---|
| API 全套 `pytest apps/api/tests -q --cov=apps/api/app --cov-fail-under=80` | **237 passed、6 skipped；覆盖率 93.22%** | 六项需要一次性 PostgreSQL；本地未计通过 |
| 合成 Tutor Harness | **50/50 自动通过** | 不能替代教师量表或真实 DeepSeek |
| Tutor 停止、过期认领、审核撤销、可重试冲突 | 定向用例通过 | SQLite 隔离模拟；并发双连接测试待 PostgreSQL CI |
| SQLite `0006` 迁移 | 空库升级→降级→升级及 `alembic check` 通过；带一条 Tutor 回合的升级→降级通过，处理中回合降级转 `failed` | 仅合成库；未触碰真实数据库 |
| Ruff、文档编号、编译与差异检查 | 通过 | GitHub CI 与独立复核待执行 |

带数据降级首次暴露约束错误：只把 `processing` 改为 `failed` 而未清空认领字段会失败。修复后同一合成库复测通过，回归测试已纳入 API 套件。

2026-10-09 差异复核补强两处边界并通过全量回归：过期认领继续优先拒绝不能核验的高亮请求；资料撤销导致答案降级时，保留 Provider 已返回的令牌用量与模型标识。停止后的迟到结果仍丢弃，计费用量的独立审计继续留给总预算任务。

安全差异扫描 `0394bbd9-32d1-47da-a300-172fc8cfabd5` 已完成并封存，生产源文件覆盖 5/5，未发现可报告的新增安全问题。包含独立架构与 Tutor 服务源码复核，不替代 REV-001/002 的非作者签署。扫描后只调整测试与文档：修复测试计划表格连续性、同步 0006 恢复路径，并让 PostgreSQL 并发用例同时覆盖正常完成与外呼期间停止；服务源文件 blob 仍为 `d2f4ea56181964a140996f7756ac261a8987b34e`。新增 PostgreSQL 分支仍待 CI。

扫描宿主返回的 Token 汇总为 18,583,571，计量标注 `partial` 且带 `token_record_invalid` 告警；此数值不作为准确的独立扫描成本。完整报告及结构化证据由 Codex Security 持久保存，扫描 ID 用于定位。

## 开放风险与交付门禁

- PostgreSQL 中的并发续传、迁移往返、数据恢复作业和持久化浏览器须由新提交 CI 复验。当前 `main` 的八项 CI 只证明变更前状态。
- 跨进程及重启后的 DeepSeek 总预算、真实供应商协议/成本、输入隐私审核和教学质量量表未完成；默认 Stub 与仅限白名单 `.invalid` 合成账号的本地测试门禁保持不变。外部请求即使结果被停止丢弃也可能计费，仍需预算审计。
- 迁移到 `0006` 或回滚到 `0005` 前必须停止 Tutor 流量；真实或候选数据库迁移须在单独批准和演练后执行。非作者评审、REV-001/002 与候选验收不能由本报告代签。
- 本分支未包含根工作树已有 K-Means 修改或 `聚类大创/`。提交、PR、CI 与 Owner 合并状态须在实际发生后补录。

## Git 与一次性 PostgreSQL CI 实证

上述待 CI 内容保留为提交前快照。用户批准后，实现提交 `b8e93e7d3a3b9e7a8d1018342cecedd079dd3248` 创建 [PR #31](https://github.com/Vantalens/Clustering-Smart-Learning/pull/31)。[CI 37897370638](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37897370638) 的 `api`、`web`、`docs`、`secret-scan`、`postgres`、`recovery`、`e2e`、`e2e-postgres` 全部通过；API 为 237 passed/6 skipped、覆盖率 93.22%，独立 `postgres` 作业实际执行 12 passed，包含并发续传正常完成与外呼期间停止两种情况。持久化浏览器为 2 passed。

一次性 PostgreSQL 恢复作业核验 19 张表，并成功上传 [审计工件 11601116230](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37897370638/artifacts/11601116230)。合成小样本备份 0.139240 秒、恢复并核验 0.343346 秒，仅是暂停写入条件下的 CI 测量，不能视为候选环境 RTO/RPO。Codex 评审当时仍在运行；Copilot 因配额未执行评审。后续文档补录提交仍须核对其自身 CI；真实数据库迁移、Owner 合并、独立签署及跨进程预算等门禁仍按上节保留。
