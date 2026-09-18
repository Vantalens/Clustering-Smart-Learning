# TASK-006～010 K-Means 算法与内存实验 API 阶段报告

日期：2026-09-18
状态：`in_review`（本地实现和测试完成，Owner 集成审查待补）
源分支：`agent/task-006-010-backend-algorithm-closure`
基线提交：`570e224`
实现提交：`c6e26ca`
目标：在 ADR-007 内存模式下形成可复现的 K-Means 后端闭环

## 1. 范围与边界

本阶段覆盖 TASK-006～010：输入规范化、确定性 random/K-Means++ 初始化、assign、update、距离事实、SSE、空簇重播种、收敛/最大迭代、K-Means 公共载荷和 initialize/step/run/reset API。

不包含 TASK-005 数据库与迁移、账号、跨设备恢复、正式前端工作台、AI Tutor、外部模型和其他聚类算法。状态仍为进程内存，重启后丢失；不声明生产持久化能力。

## 2. 影响面检查

执行了以下静态检查：

```powershell
rg -n "contracts|ExperimentFrame|ExperimentSnapshotExport|HealthResponse" apps packages .github
rg -n "TASK-006|TASK-007|TASK-008|TASK-009|TASK-010|REQ-004|TEST-004" docs apps packages
```

结论：算法核心位于 `apps/api/app/algorithm`，不依赖 FastAPI、Tutor、数据库或 Web；实验内存服务位于 `apps/api/app/experiments`，负责版本、幂等、锁和 HTTP 适配；根目录 `clustering_algorithms.py` 未被生产路径导入。NumPy 已提升为 API 生产依赖，参考算法依赖仍保留在 `algorithm` 组。

## 3. 实现证据

- 输入按点 ID 稳定排序；点数、ID、有限坐标、K、种子、最大迭代和容差均有边界校验。
- random 和 K-Means++ 使用 NumPy PCG64；零权重时从剩余点 ID 中确定性选择。
- assign 输出每个点到全部中心的平方距离和选中中心；update 输出中心、位移、SSE、标签变化及空簇远点重播种。
- 终止状态区分 labels stable、tolerance 和 max iterations；传输 UUID 不参与算法确定性比较。
- API 支持 initialize、step、run、reset；幂等键、版本冲突、未知实验和非法输入均不会产生部分状态。
- Python 和 TypeScript 新增 K-Means 配置/载荷类型及验证器，保留通用 `ExperimentFrame` 和 schemaVersion 1。

## 4. 实际验证

| 检查 | 结果 |
|---|---|
| `uv run ruff check apps/api scripts workers` | 通过 |
| `uv run pytest apps/api/tests -q` | 33 passed |
| `uv run pytest apps/api/tests --cov=apps/api/app/algorithm --cov-report=term --cov-fail-under=95` | 33 passed；算法核心 97.93% |
| API 整体覆盖率 | 97.17% |
| `pnpm lint:web` | 通过 |
| `pnpm typecheck:web` | 通过 |
| `pnpm test:web` | 2 个测试文件、6 项测试通过 |
| `pnpm build:web` | 通过 |
| `uv lock` | 通过；NumPy 纳入生产依赖 |
| `pnpm audit --audit-level high` | 通过；无已知高危漏洞 |
| `pip-audit --strict` | 通过；无已知漏洞（仅有依赖元数据警告） |
| `docker compose -f infra/compose.yaml build api` | 通过；镜像包含 `numpy==2.3.5` |
| 容器真实 HTTP smoke test | 通过；ready、initialize/step/run、422、404、409 |
| 干净临时目录锁定安装与回归 | 连续 2 次通过；API 33 passed，Web lint/typecheck/test/build 通过 |
| GitHub PR #8 CI | `api`、`web`、`docs`、`secret-scan` 全部通过 |

测试覆盖初始化、输入边界、重复点、全同点、距离事实、SSE、空簇、最大迭代、幂等、版本冲突、完整 API 闭环和双端契约验证。

## 5. 未完成审计项

- Docker Compose 配置解析通过；已构建 API 镜像并确认生产安装包含 `numpy==2.3.5`。真实容器 HTTP 已验证健康检查、`initialize → step → run`、422、404 和 409 路径，验证后已关闭容器。
- 已在隔离临时目录完成锁定安装，并连续两次通过 API 与 Web 回归；首次尝试受主机 uv 全局缓存权限影响，改用临时 `UV_CACHE_DIR` 后通过。
- 当前工作分支已提交 `c6e26ca`、`fd70fcb` 并推送；PR #8 已创建，首轮 `api`、`web`、`docs`、`secret-scan` CI 全部通过，等待 Owner 合入。
- GitHub CLI 设备认证已恢复并通过远端 `main` 可达性验证；当前分支仍未 commit、push 或创建 PR，因此 CI 状态尚未验证。
- FastAPI TestClient、Vitest native config loader 的已有弃用警告仍为非阻断项。

## 6. 回滚与验收

本阶段无数据库迁移和外部服务变更；可按 TASK-006～010 的原子提交分别 revert。通过 Owner 集成评审、Docker、干净环境复现、CI 和 PR 合入前，不进入发布 Tag 或 Gate-2。
