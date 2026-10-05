# TASK-018 浏览器 E2E CI 接入记录

日期：2026-10-05（北京时间）
分支：`agent/task-011-workbench-e2e`；起点为 PR #18 提交 `73f55fe`，其基础 `main` 为 `1461a49`
范围：仅让 PR #18 已有的浏览器测试在 GitHub CI 中运行，不改变产品运行时、公共接口或数据模式。

## 影响面与验收

- `playwright.config.ts` 使用 Edge 通道；内存 API 与 Web 的启动、串行执行和失败截图/轨迹保持原配置。
- `.github/workflows/ci.yml` 增加独立 `e2e` 作业，使用仓库固定的 uv、Node、pnpm 和锁文件，在 GitHub Ubuntu 24.04 运行器上核对预装 Edge 版本后运行 `pnpm test:e2e`；报告和失败轨迹保留 14 天。作业不使用真实账号、数据库或模型凭据。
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

首轮 CI 的 `playwright install --with-deps chromium` 在安装步骤持续超过八分钟且尚未进入测试；第二轮 `playwright install --only-shell chromium` 也在浏览器下载步骤持续超过三分钟。两轮被后续代码取代后均由开发者取消，没有被记录为测试通过。GitHub Ubuntu 24.04 运行器软件清单包含 Edge，因此最终代码改用预装 Edge，不再下载浏览器。

## GitHub CI 结果

- 用户已对本任务 4 文件关键 CI 提交、推送及跟进作出明确批准。最终代码提交 `165456f` 对应的 [CI 运行 37282807699](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37282807699) 已完成，`api`、`web`、`docs`、`secret-scan`、`e2e` 五项全部成功。
- `e2e` 日志记录 Runner 的 Microsoft Edge 154.0.4258.37；8 个用例中 **7 passed、1 skipped**，耗时 53.3 秒。500 点用例单次 init 1120ms、run 9022ms，仅是共享 Runner 的一个样本，不构成候选 P95。
- [Playwright 报告工件](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37282807699/artifacts/11332993313) 已上传，大小 218231 字节，保留 14 天。旧运行 [37281030681](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37281030681) 与 [37282208732](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37282208732) 结论均为 `cancelled`，不可当作成功运行。

## 后续门禁

- PR 更新后的最终提交及检查需与本报告的 CI 结果保持一致；非作者评审与 Owner 合并仍待完成。
- 非作者复核测试断言及 CI 轨迹。现有 1 条跳过的完整语义事件离线补传、持久化账号、跨设备恢复和正式候选性能均不由本作业代签。
- `e2e` 作业稳定后，由 Owner 判断是否把它设置为 `main` 的必需检查；当前 PR 与绿色 CI 也不等于独立签署或 RC 验收。

## PR #18 后续复核（2026-10-05）

- 将已合入的 PR #17/#20 同步到验收分支（`main` `0e0d0d3`），保留原 Edge 内存作业，并增加独立的 PostgreSQL 持久化浏览器作业。新用例注册合成账号、生成离线语义事件、校验事件 ID 回放去重，再以隔离浏览器上下文恢复实验。
- 修正 Windows `pnpm dev` 停止时只结束外层 shell 的风险：Windows 先请求关闭整个进程树，5 秒后仍存活才强制结束；POSIX 使用独立进程组并在超时后强制结束。诊断输出不再暴露机器专属安装路径。
- `node --test scripts/dev-process-tree.test.mjs`：6 项通过；Windows 临时父子进程树烟测确认外层进程与 Node 后代均退出。Playwright 用例发现结果为内存 8 项、PostgreSQL 专用 1 项；新增持久化用例 TypeScript 检查、Web lint/typecheck、文档编号检查、CI YAML 解析和差异空白检查通过。
- 本机没有运行真实 PostgreSQL 浏览器流程；本机 pnpm 全局包装器无法打开项目锁定版本元数据的 SQLite 数据库，所以没有重装依赖。最终合并验证以更新提交的 GitHub CI 为准。
