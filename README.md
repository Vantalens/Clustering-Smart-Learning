# 聚类智学

认知驱动的聚类算法智能教学与可视化实验平台。`main` 已交付六算法、账号持久化、实验工作台和 Tutor Stub；发布候选验收尚未完成。

## 当前状态

- 已验证的 K-Means 后端里程碑：PR #8 合并提交 `06f6c28`；Owner 文档审计已通过 PR #10 合入（`805bc17`），其后续记录更新通过 PR #11 合入（`a152a1a`）。当前工作基线以 `main` 最新提交为准。
- 当前基线：`main` 为 `f09bf26`，已合入进度与分工 [PR #26](https://github.com/Vantalens/Clustering-Smart-Learning/pull/26)；[合并后七项 CI](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37741490707) 成功。完整需求验收与独立签署仍开放；当前分工和证据见[项目进度](docs/开发计划/progress.md)。
- 内存模式仅用于隔离测试与本地演示。候选模式要求 PostgreSQL、迁移版本、账号鉴权和 HTTPS 站点来源；当前没有 PostgreSQL 候选验收记录。
- AI Tutor 默认使用确定性 Stub；外部提供方方向已改为 DeepSeek，真实账号、隐私与教学审核前保持关闭。50 条合成 Harness 已自动通过，人工教育审核尚未完成。
- `TUTOR_PROVIDER=deepseek` 仅允许在 `APP_ENV=local`、`DEEPSEEK_SYNTHETIC_ONLY=1`、服务端密钥与明确的 `DEEPSEEK_TEST_USER_IDS` 白名单齐备时用于 `.invalid` 测试账号；`DEEPSEEK_TEST_CALL_LIMIT`（默认 1，最多 20）和 `DEEPSEEK_MONTHLY_TOKEN_LIMIT`（默认调用上限 × 17,408）约束数据库月度共享预留，重启和停止不会清空账本，其余账号仍用 Stub。操作方须确认测试问题确为合成内容；当前未执行真实供应商调用，详见[ADR-015](docs/开发计划/25_架构决策_ADR-015_DeepSeek提供方.md)和[GAP 实施契约](docs/开发计划/27_GAP-008_015_IMPLEMENTATION.md)。
- 行为观察 Worker 默认由 `OBSERVER_ENABLED=false` 禁用；只有显式开启、持久化模式和用户本人开启提示后才可能生成候选。

## 目录

```text
apps/web/                   Next.js 学习页、实验工作台和 Tutor 面板
apps/api/                   FastAPI 账号、实验、Tutor、研究与观察服务
workers/observer/           有界批次的独立观察 Worker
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

教程参考实现和 scikit-learn 对照依赖属于可选组，需要额外执行 `uv sync --locked --group algorithm`；API 生产运行时只需要锁定的核心依赖。

## 启动

本地内存演示可执行 `pnpm dev` 同时启动 API 与 Web；`pnpm dev -- --port 3100` 仅改变 Web 端口，API 仍使用 8000。按 Ctrl+C 停止两项服务。账号、历史与 Tutor 仍需下述 PostgreSQL 配置。

分别打开终端：

```powershell
uv run uvicorn app.main:app --app-dir apps/api --reload --port 8000
pnpm --filter @clustering/web dev
uv run python -m workers.observer.main
```

访问 `http://127.0.0.1:3000/`、`/learn` 和 `/lab/demo`。内存模式只支持无账号的实验演示；需账号、历史和 Tutor 的完整本地路径必须先配置独立 PostgreSQL 并完成获准的迁移。API 健康接口位于 `http://127.0.0.1:8000/health/live` 和 `/health/ready`。

实验 API 位于 `/api/v1/experiments/initialize`、`/step`、`/run` 和 `/{experimentId}/reset`；内存模式在 API 进程重启后丢失状态。六类算法与专用帧的当前本地实现见[阶段报告](docs/阶段报告/S5/LOCAL_INTEGRATION_2026-10-03.md)。

候选环境使用 `infra/candidate/compose.yaml` 的 PostgreSQL、迁移、Web/API 与 HTTPS 同源代理。Web 镜像构建时传入 `NEXT_PUBLIC_API_BASE_URL` 为空和 `API_PROXY_TARGET=http://api:8000`，把同源 `/api/v1` 代理写入路由清单；启动时改变环境变量不能改写已构建的代理目标。对外 `PUBLIC_SITE_URL` 为同一 HTTPS 来源。API 与 Web 若使用不同主机，主机 Cookie 的 CSRF 读取方式无法正常执行写请求。`infra/compose.yaml` 保留为内存演示配置。当前候选编排已完成本机合成验证，正式候选、固定 main SHA、独立签署和容量恢复仍待验收。

### 本地使用 AI Tutor

账号、学习记录和 Tutor 可用路径使用独立的合成 PostgreSQL，默认提供当前实验帧事实的 Stub 回答。先运行 Docker Desktop，再在项目根目录准备本任务专用库：

```powershell
uv run python -m scripts.local_tutor prepare
```

分别打开两个终端运行：

```powershell
uv run python -m scripts.local_tutor api
uv run python -m scripts.local_tutor web
```

若 API 端口 8000 被 Windows 保留，可在私有 `.report_work/local-tutor/runtime.json` 中设置 `LOCAL_API_PORT`，例如 `"18000"`，然后重启 API 和 Web。启动器仍仅监听回环地址，并同步本地 Web 代理。

Web 启动器要求 Node 26.4.0；可在忽略目录 `.report_work/local-tutor/runtime.json` 的 `NODE_EXECUTABLE` 字段指向已安装的对应版本，不改系统 PATH。访问 [学习页](http://127.0.0.1:3000/learn)，注册或登录，点击“开始新实验”，待会话恢复后初始化，再在右侧 AI Tutor 提问，例如“当前阶段是什么？”或“当前 SSE 是多少？”。Tutor 回答锚定当前可见帧，切换时间轴或实验后旧动作会被拒绝。待审核资料不作为 approved 知识片段。

`/challenges` 提供预测、双侧实验、解释与帧引用、程序核验和无辅助测评。合成任务只对显式本地开关下的 `.invalid` 测试账号显示；教师审核后才可受控导入真实内容。提交解释保留人工评分状态。交付边界、证据与审核入口见 [GAP-008～015 交付记录](docs/阶段报告/S6/GAP_008_015_DELIVERY_2026-10-11.md)。

## 检查与测试

```powershell
uv run python scripts/validate_docs.py
uv run pytest
pnpm lint:web
pnpm typecheck:web
pnpm test:web
pnpm build:web
uv run python clustering_algorithms.py --demo
docker compose -f infra/compose.yaml config
```

## 文档入口

项目计划、追踪矩阵、测试计划、风险登记、发布回滚和进度记录统一维护在 [`docs/开发计划/`](docs/开发计划/00_文档索引_README.md)。通用团队规范位于 [`docs/开发标准/`](docs/开发标准/README.md)。2027 年度申报工作稿与待核查事项见[申报准备索引](docs/申报准备/2027/00_材料索引与事实核验.md)。

## 分支与交付

项目只保留 `main` 作为长期分支。任务从最新 `main` 创建短生命周期的 `agent/<任务说明>` 分支，经 PR 和 CI 检查后由 Owner 合回 `main`；不设置 Reviewer 数量作为强制合并门禁。`main` 仍要求 CI 通过，并禁止直接 push、强推和删除。发布候选和正式版本使用 Tag 及同一提交 SHA 的测试证据记录。S0 基线已通过 PR #4 合入，TASK-004 已通过 PR #6 合入，Owner 任务与文档审计已通过 PR #10 合入；正式 Reviewer 签署仍按门禁单独完成。
