# GAP-001：Observer 数据库迁移门禁修复

状态：实现与本地定向验证完成，待用户确认后再进入 GAP-002。
基线：`main` `4af31b24195892960dfbb162db253a2f413ee3ef`。
源分支：`agent/tutor-gap-001-007`；目标分支：`main`；关联问题：GAP-001；任务：TASK-GAP-001。

## 范围与验收

本阶段只修复 API 与 Observer 对当前数据库迁移版本认知不一致的问题，不修改数据库结构、迁移文件、Observer 业务规则或 Tutor 功能。

- TEST-GAP-001-A：运行时要求的版本必须等于 Alembic 唯一 head。
- TEST-GAP-001-B：Observer 在当前版本下通过启动门禁并进入批处理。
- TEST-GAP-001-C：空版本、旧版本、未知版本和多 head 状态必须在处理事件前失败。
- TEST-GAP-001-D：既有 Observer 候选识别与授权会话处理回归通过。

## 根因与修复

API 在 `apps/api/app/main.py` 要求 `20261008_0006`，Observer 则独立硬编码 `20261003_0004`。数据库升级后，API 可以启动而 Observer 必然拒绝启动。

新增共享的数据库版本门禁 `apps/api/app/persistence/revision.py`，由 API 和 Observer 共用。测试读取 Alembic 脚本目录并要求共享版本等于唯一 head，使后续新增迁移但忘记更新运行时门禁时能够在测试阶段失败。

版本不匹配时只报告组件名、要求版本和发现版本，不输出连接串或凭据。回滚方式是撤销共享门禁及其两个调用点；本次没有数据迁移或数据回滚需求。

## 影响面与审核

`rg` 检查了 `alembic_version`、`REQUIRED_REVISION`、`20261003_0004`、`20261008_0006` 和 Observer 调用关系。运行时代码中的版本要求现只保留在共享模块；迁移测试中的历史版本号仍用于升级/降级场景，不属于运行时漂移。

代码审核覆盖正确性、异常路径、安全、性能和可维护性：门禁只在进程启动时执行一次轻量查询，不扩大数据库权限，不改变事务或事件处理路径。未发现需要登记的新 P0/P1 或安全问题。

## 本地验证

- Ruff：变更 Python 文件检查通过。
- 定向 Pytest：`test_database_revision.py` 与 `test_observer_service.py` 共 **17 passed**。
- 变更模块覆盖率：共享版本门禁 **100%**，Observer 入口 **83%**，合计 **86%**。
- Alembic：本阶段验证时为 `20261008_0006 (head)`；GAP-004 新增 `20261010_0007` 后，共享版本门禁已同步随 head 前移，避免再次硬编码漂移。
- `git diff --check`：通过。

定向测试报告了既有 SQLite Fixture 的未关闭连接警告，不影响本次断言结果，后续应由测试基础设施任务单独治理。本机未配置一次性 PostgreSQL，因此没有把真实 PostgreSQL Worker 启动声明为已验证。全量测试在本机既有套件中出现无诊断长时间等待，已中止；这不影响上述定向测试结果，但 CI 的 PostgreSQL 与全量回归仍是合并门禁。

## RACI 与门禁

- Responsible / Executor：Codex。
- Accountable：项目 Owner。
- Consulted / Informed：刘可欣及团队维护者。
- 阶段角色：实现与自审完成，等待用户验收。
- Git：尚未提交、推送或创建 PR；关键提交需用户确认。
