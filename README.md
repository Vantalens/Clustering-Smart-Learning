# 聚类智学

认知驱动的聚类算法智能教学与可视化实验平台。当前仓库处于 S0 工程基线阶段：先建立可复现的 Web、API、Worker 和公共契约入口，再进入 K-Means 业务闭环开发。

## 当前状态

- 当前工作基线：`main@83ede24`；TASK-004 工作分支为 `agent/task-004-public-schema`。
- 当前阶段：S1 开始，Gate-1 已由项目 Owner 批准通过；TASK-004 公共 Schema 已完成本地实现、测试、代码审核和本地原子提交，状态为 `in_review`，尚未 push 或创建 PR。TASK-006 将在 TASK-004 合入后单独开始。
- 持久化模式：服务端内存模式，仅用于验证实验契约；不承诺跨进程或跨设备恢复。
- AI Tutor：未启用；不调用外部模型服务。
- 行为观察 Worker：入口已提供但默认禁用，不读取数据库、不分析行为、不主动提示。

## 目录

```text
apps/web/                   Next.js 前端最小应用
apps/api/                   FastAPI 健康检查和版本入口
workers/observer/           独立的观察 Worker 占位入口
packages/contracts/         前后端共享契约类型
infra/                      本地编排和容器扩展位置
scripts/                    文档与工程检查脚本
docs/                       需求、架构、实施、测试和发布事实源
clustering_algorithms.py    现有算法数值自检入口
```

## 环境要求

- Python `3.13.9`
- Node.js `26.4.0`
- pnpm `11.13.1`
- uv `0.11.29`

首次准备本地配置：

```powershell
Copy-Item .env.example .env
uv sync --locked
pnpm install --frozen-lockfile
```

## 启动

分别打开终端：

```powershell
uv run uvicorn app.main:app --app-dir apps/api --reload --port 8000
pnpm --filter @clustering/web dev
uv run python workers/observer/main.py
```

访问 `http://127.0.0.1:3000/`、`/learn` 和 `/lab/demo`。前端会展示 API 就绪状态；API 直接访问 `http://127.0.0.1:8000/health/live` 和 `/health/ready`。

## 检查与测试

```powershell
uv run python scripts/validate_docs.py
uv run pytest
pnpm lint:web
pnpm typecheck:web
pnpm test:web
pnpm build:web
python clustering_algorithms.py --demo
docker compose -f infra/compose.yaml config
```

## 文档入口

项目计划、追踪矩阵、测试计划、风险登记、发布回滚和进度记录统一维护在 [`docs/开发计划/`](docs/开发计划/00_文档索引_README.md)。通用团队规范位于 [`docs/开发标准/`](docs/开发标准/README.md)。

## 分支与交付

项目只保留 `main` 作为长期分支。任务从最新 `main` 创建短生命周期的 `agent/<任务说明>` 分支，经 PR 和 CI 检查后由 Owner 合回 `main`；不设置 Reviewer 数量作为强制合并门禁。`main` 仍要求 CI 通过，并禁止直接 push、强推和删除。发布候选和正式版本使用 Tag 及同一提交 SHA 的测试证据记录。S0 基线已通过 PR #4 合入 GitHub main，当前合并提交为 `090f978`。
