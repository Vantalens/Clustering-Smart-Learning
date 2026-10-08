# TASK-038：PostgreSQL 合成数据恢复演练

状态：PR 分支八项 CI 已通过，待代码评审与 Owner 合并；版本：v0.4.0；复核日期：2026-10-08。
基线：`main` `aa2228b1130743490ea6b4a3c91a3d8efad3cb5f`；关联 REQ-012、FLOW-009、TASK-038、TEST-021。原草稿基线为 `71b3038`，其工作树未改动。

## 范围和安全边界

现有 `postgres` CI 验证空库 Alembic 升级/降级、JSONB、事务与所有权，但没有带数据的备份恢复。此任务新增独立 `recovery` CI 作业，使用一次性 PostgreSQL 17 服务、固定合成账号和新建的随机源库/恢复库；不修改生产迁移、公共 API 或真实数据。

影响面检查：`rg` 核对 TEST-021、TASK-038、现有 PostgreSQL 集成测试、迁移链和 CI 工作流，确认当前没有 `pg_dump`/`pg_restore` 演练入口。新脚本仅调用既有认证、会话、实验服务写入合成数据；被调用的公共契约与数据库迁移文件均无修改。

演练入口必须核对 `CI=true`、GitHub 服务容器 ID、固定的 loopback 管理库 URL、容器镜像版本和数据库初始空状态。禁止传入已有业务库名、连接参数覆盖或远端地址；不执行 `DROP DATABASE`、`pg_restore --clean` 或覆盖现有表。备份文件留在临时目录且不上传；公开的 JSON 报告只含表名、行数、摘要、迁移版本、耗时和 CI SHA，不含凭据或原始行。

## 预定步骤和验收

1. 在新源库升级到 `20261003_0004`，通过现有服务写入合成账号、会话、实验命令/帧与事件，冻结全部公开表的规范化行摘要和行数。
2. 使用容器内 PostgreSQL 客户端执行 `pg_dump -Fc`；记录文件 SHA-256、大小和耗时，检查归档目录可读。备份后不再向源库写入。
3. 源库升级到 `20261004_0005`，确认旧表数据不变、新表为空；降级到 `20261003_0004` 后再次核对数据与版本。新增表若有数据则拒绝降级。
4. 在新建、空的恢复库使用 `pg_restore --single-transaction --no-owner --no-acl` 恢复，核对所有公开表的规范化行摘要、行数和 Alembic 版本；计量从恢复开始到核对完成的耗时。
5. 输出可审计的 JSON 报告，CI 校验各阶段一致性；故障时报告失败且不伪造 RTO/RPO。无并发写入的合成观测数据丢失量为 0，仅是该演练条件下的结果。

源/恢复库只在 GitHub 一次性服务内创建，由 CI 生命周期回收。若运行环境缺少服务容器或无法验证其来源，入口直接拒绝。演练失败时覆盖可能残留的成功报告，仅输出失败状态、CI 标识和错误类别，不记录异常正文或连接串；CI 仍以非零码失败。回退此变更为移除独立 CI 作业和演练脚本；已有迁移、API 与数据不需回滚。

[PostgreSQL 17 备份说明](https://www.postgresql.org/docs/17/app-pgdump.html) 和 [恢复说明](https://www.postgresql.org/docs/17/app-pgrestore.html) 是自定义格式及单事务恢复的依据；[GitHub Actions `job.services` 文档](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts) 明确给出服务容器 ID。客户端在服务容器内执行，不依赖运行器预装的 PostgreSQL 客户端。

## 本地验证（最新主线移植）

- 使用原草稿已锁定的 Python 3.13.9 虚拟环境在最新主线代码上运行，未更改依赖或迁移。`test_postgres_recovery_drill.py` 的 **13 项**安全与失败审计测试通过；API 全量 **231 passed、4 skipped，覆盖率 93.22%**。四项跳过是本机无一次性 PostgreSQL 服务的既有集成测试。
- Ruff 全范围、文档编号、Python 编译、CI YAML 解析和暂存差异检查通过。
- 本机未执行真实 PostgreSQL 备份/恢复；因此本地结果不证明 `pg_dump`、迁移、`pg_restore` 或恢复耗时，该路径必须由新 CI 作业验证。

## PR 分支 CI 补录

提交 `320127f8c3517bab0b4a19f2caf8cfd1d7901bcf` 的 [CI 37778849407](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37778849407) 已完成，`recovery` 连同原七项作业均成功。`recovery` 作业在 GitHub 一次性 PostgreSQL 17 服务中执行备份、0004→0005→0004 迁移往返及空库恢复；日志报告核对 **19 张表**，备份 **0.139718 秒**，从恢复启动到摘要核验完成 **0.354931 秒**。[审计工件 11551117808](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37778849407/artifacts/11551117808) 已上传，仅含报告，不含备份档案。该 CI 时间只描述此合成小数据集和当次运行器。

## 验收边界

通过该作业只能证明固定合成数据、当前迁移链与 PostgreSQL 17 客户端的备份/恢复路径。报告中的 `restore_rto_seconds` 只量测从恢复启动到行摘要核验结束的时间；`synthetic_observed_rpo_seconds=0` 只适用于备份前已暂停写入的合成条件，均不得当作真实服务 RTO/RPO。TEST-021 的代表性候选环境演练、真实容量下的 RTO/RPO、备份保存与加密策略、非作者复核和 RC 门禁仍需单独签署。
