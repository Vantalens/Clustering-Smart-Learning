# TASK-038：PostgreSQL 临时库集成检查

状态：PR #17 已创建；首轮五项 CI 通过，待独立评审与 Owner 合并。
日期：2026-10-04。
基线：`origin/main` `1461a49`。
关联：REQ-001、REQ-005、REQ-012；TASK-038；TEST-006、TEST-007、TEST-021。

## 变更边界

- 在 PR CI 中启动仅供该作业使用的 PostgreSQL 17 临时库；不连接候选或真实学习者数据库。
- 通过 Alembic 从空库升级到当前 head，核对 schema 漂移和 JSONB，空库回退一个版本后再升级。
- 用合成账号和固定 K-Means 数据检查两客户端争用同一预期版本时恰有一笔成功；幂等重试返回原响应；失败写入整笔回滚；跨所有者读取拒绝。
- 测试代码仅在显式设置本地临时库 URL 时运行，且检查 URL 指向回环主机及专用库名。普通 API 测试作业跳过它。

## 验收与风险

CI 必须显示独立 `postgres` 作业通过，且现有 `api`、`web`、`docs`、`secret-scan` 不退化。一次成功的 PostgreSQL 集成运行只能补充 TEST-006/007 的数据库证据和 TEST-021 的空库迁移证据；不能据此勾选完整 TEST-021。带数据备份与恢复、RTO/RPO、候选 HTTPS/鉴权、多进程与跨设备浏览器 E2E、独立安全审核仍需另行验证。CI 临时库的降级会删表，仅在空库、无真实数据时执行。

任何生产或已有数据迁移不属于本任务。

## 开发者本地验证（2026-10-04）

| 检查 | 结果 | 边界 |
| --- | --- | --- |
| `pytest -q --basetemp=.pytest-tmp -p no:cacheprovider` | 114 passed、3 skipped；另有 2 条现有依赖弃用警告 | 3 条跳过均为新 PostgreSQL 用例，本机没有可用的临时 PostgreSQL |
| `ruff check apps/api scripts workers` | 通过 | 仅静态检查 |
| `python scripts/validate_docs.py` | 编号检查通过，15 REQ/31 TEST 定义唯一 | 不代表独立评审 |
| 工作流 YAML 解析、`git diff --check` | 通过 | 不代表 GitHub Actions 实际执行 |

开发者已检查差异范围：只增加隔离数据库 CI 作业与集成测试，并补充测试计划和本报告；不改业务代码、现有迁移或真实数据。提交前尚无非作者复核或 PostgreSQL 实测结论；提交后的 CI 证据见下节。

## GitHub CI 实证（2026-10-04）

- [PR #17](https://github.com/Vantalens/Clustering-Smart-Learning/pull/17) 的代码提交为 `c1de08e`；[首轮 CI](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37207568592) 的 `api`、`web`、`docs`、`secret-scan`、`postgres` 五项均通过。
- `postgres` 作业日志明确显示 `3 passed, 5 warnings in 1.23s`，没有跳过。测试实际覆盖 Alembic 空库升级、漂移检查、空库回退再升级、JSONB、实验并发版本冲突、幂等重试、所有权、失败回滚及事件缺口/去重/批次回滚。
- 日志另有 5 条警告，其中包含 Alembic 配置缺少 `path_separator` 的弃用提示；本轮没有修改迁移配置。后续依赖升级前需复核该提示。
- 开发者差异自审未发现本 PR 的阻断问题。此记录不是非作者代码审查或 TEST-021 完整签署；备份恢复、RTO/RPO 和候选环境验证仍未执行。

## 2026-10-05 评审修复待 CI 复核

PR 审核指出空库降级前的两条 `assert` 在 `python -O` 下会消失，可能使误配的已有数据库进入迁移；并发用例的线程可能超过 `future.result` 的等待上限。现已将 URL 与非空库检查改为无条件抛错，并对该测试引擎连接设置 10 秒锁等待、25 秒语句上限。本机在 `python -O` 下以无真实数据库的模拟输入验证两道保护仍会拒绝，Ruff 与差异检查通过。实际 PostgreSQL 并发与迁移仍以新提交的 `postgres` CI 作业为准；真实有数据恢复仍不在此测试范围内。

## 2026-10-05 DSN 路由参数补充修复待验证

评审进一步指出，SQLAlchemy PostgreSQL URL 的查询参数可覆盖驱动收到的主机、端口或数据库名，使表面上的回环地址检查不足以证明实际连接仍指向本地临时库。现将 DSN 校验收紧为只接受无查询参数、`127.0.0.1:5432/clustering_ci` 的专用地址，并加入 `host`、`hostaddr`、`port`、`dbname`、`service` 路由覆盖回归用例。此修复尚未提交或推送，回归测试与新 CI 待验证；在完成前不合并 PR #17。
