# TASK-018 浏览器 E2E CI 接入记录

日期：2026-10-05（北京时间）
分支：`agent/task-011-workbench-e2e`；起点为 PR #18 提交 `73f55fe`，其基础 `main` 为 `1461a49`
范围：仅让 PR #18 已有的浏览器测试在 GitHub CI 中运行，不改变产品运行时、公共接口或数据模式。

## 影响面与验收

- `playwright.config.ts` 在 CI 选用随 Playwright 安装的无头 Chromium，本地继续使用系统 Edge；内存 API 与 Web 的启动、串行执行和失败截图/轨迹保持原配置。
- `.github/workflows/ci.yml` 增加独立 `e2e` 作业，使用仓库固定的 uv、Node、pnpm 和锁文件，在 GitHub Ubuntu 24.04 运行器上安装与 Playwright 匹配的 Chromium 无头包并运行 `pnpm test:e2e`；报告和失败轨迹保留 14 天。作业不使用真实账号、数据库或模型凭据。
- 测试计划明确：这套内存浏览器基线只覆盖 TEST-005、TEST-006 前端冲突以及 TEST-008 的断网草稿重试等已写用例；语义事件补传仍为显式跳过。PostgreSQL、跨设备恢复、浏览器品牌差异和候选 P95 有独立验收门禁。

影响面搜索：`rg -n "playwright|test:e2e|CI|TEST-005|TEST-008" README.md docs/开发计划 .github tests/e2e playwright.config.ts`。调用链为 CI `e2e` 作业 → Playwright 配置 → API/Web 开发服务器 → `tests/e2e`；没有业务模块反向依赖测试代码。

## 开发者本地证据

| 检查 | 结果 |
|---|---|
| `uv sync --locked`、`pnpm install --frozen-lockfile` | 成功；pnpm 11.13.1，锁文件未改 |
| `pnpm exec playwright test --list` | 5 文件、8 个用例 |
| Windows + Edge，预先启动 API/Web，Playwright 复用服务器 | 7 passed、1 skipped，退出码 0；500 点单次 init 446ms、run 7270ms，仅是本机样本 |
| `CI=true` + 本地无头 Chromium，Playwright 自动启动服务器 | 7 项显示通过、1 项跳过；Windows 上服务器清理未正常退出，人工中断后退出码 1，不能当作干净通过证据 |
| `python scripts/validate_docs.py`、CI YAML 解析、`playwright test --list`、`git diff --check` | 通过 |

本机 pnpm 默认状态目录无写入权限；本地安装时仅将 `PNPM_HOME`、store 和 uv 缓存放在该隔离工作树的忽略目录，不修改锁文件或全局配置。直接自动启动时的 Windows 退出问题已通过预先启动并复用开发服务器绕过用于本地核验；GitHub Linux 作业的实际结束状态必须以 CI 为准。

首轮 CI 的 `playwright install --with-deps chromium` 在系统依赖安装步骤持续超过八分钟且尚未进入测试。GitHub Ubuntu 24.04 运行器软件清单包含 Chromium、Chrome 和 Edge，因此后续提交改用 `playwright install --only-shell chromium`，复用运行器现有浏览器系统库；是否满足该 Runner 上的实际依赖以新一轮 CI 为准。

## 后续门禁

- 关键 CI 代码提交需按根目录 `AGENTS.md` 对具体差异取得确认。提交、PR 更新和 GitHub `e2e` 作业结果在执行后补记。
- 非作者复核测试断言及 CI 轨迹。现有 1 条跳过的完整语义事件离线补传、持久化账号、跨设备恢复和正式候选性能均不由本作业代签。
- `e2e` 作业稳定后，由 Owner 判断是否把它设置为 `main` 的必需检查；当前 PR 与绿色 CI 也不等于独立签署或 RC 验收。
