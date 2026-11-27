# 本地目录更新与六算法入口复核

版本：v0.1.0  
日期：2026-10-09  
状态：本地同步、依赖恢复和回归检查完成；未进行代码提交或发布

## 问题与更新范围

用户从 `D:\Projects\Clustering-Smart-Learning` 的文件管理器打开 cmd，按旧 README 在三个窗口启动服务。该目录位于 `agent/task-011-kmeans-workbench`，HEAD 为 `5821747b219dae0548b618cd0fb52c40ce234fb7`，且有未提交的 K-Means 工作台改动，因此只加载 K-Means 实验。

用户明确要求更新本地文件后，先对现有改动进行完整备份，再将同一目录切到已核实的主线提交 `4af31b24195892960dfbb162db253a2f413ee3ef`，建立本地工作分支 `agent/local-sync-20261009`。该提交包含已合入的六算法实验、账号与持久化、工作台、Tutor Stub 和项目进度记录。本次同步不构成上述功能的新增实现或完整需求验收。

本次入口说明关联 REQ-003/004。影响面使用 `rg` 和静态调用关系检查：实验路由加载 `AlgorithmLab`，该组件读取 `/api/v1/algorithms`，按算法切换 K-Means 或其他算法工作台。回归与接口检查覆盖 TEST-005/025 的相关子集，不将本次本地同步认定为完整 TEST 或发布候选验收。

## 原工作保存与恢复

- 原始分支和提交保持可用。
- 对 18 个已跟踪改动文件和 4 个新增文件逐一复制，并验证原文件与备份文件 SHA-256 一致；更新后再次校验全部 22 个备份文件。
- 备份目录：`D:\Projects\Clustering-Smart-Learning\.git\local-sync-backups\20261009T075928Z-fc8edc8f`。
- `manifest.json` 包含原分支、原提交、目标提交、文件路径、大小与 SHA-256；`files/` 保存原始字节；`unstaged.patch`、`staged.patch` 和 `original-status.txt` 保存差异与状态；`RESTORE.md` 说明恢复顺序。
- 仅对清单中的 22 个路径执行带路径限制的 stash，SHA 为 `8f0bb013a9e0f7e75a3e4eee6af4e65dc95c36e0`。stash 的新增文件树只含上述 4 个文件。
- `.worktrees/` 与 `聚类大创/` 留在原位置；本地配置和已有资料未纳入清理操作。

旧分支的未提交内容保存在备份与 stash 中，没有把旧功能代码直接覆盖到新主线。恢复前应先保存当前更新分支中的待保留工作，再切回原分支并应用记录的 stash；也可在原提交的独立工作树中逐文件恢复。备份与 stash 均保留。

## 主线之外的修改文件

- `apps/web/app/page.tsx`：首页入口改为“打开算法实验”，列出六种算法，并说明完整逐步与关键阶段的演示差异。
- `README.md`：更新主线同步基线，补充启动目录与版本核对、六算法选择位置和前后端版本排查；提供 cmd 单窗口启动方式，明确 Observer 无需用于算法演示。
- 本报告：记录本地更新、原工作保存与实际验证。

`uv.lock` 与 `pnpm-lock.yaml` 无改动。依赖按现有锁文件安装到项目 `.venv` 与 `node_modules`。安装过程中 Windows 沙箱限制了临时启动器和工具缓存写入；使用正常用户工具权限完成安装，并重新安装同一锁定版本的 Mako，以修复被中断的启动器写入。

Next 开发服务自动生成了 `apps/web/AGENTS.md`、`apps/web/CLAUDE.md`，并将 `next-env.d.ts` 中的类型路径切为开发模式的 `.next/dev/types`。这些文件变化属于本地启动产物，不属于本次入口说明补丁。

## 实际验证结果

所有下述自动检查均在更新后的 `D:\Projects\Clustering-Smart-Learning` 执行。

| 检查 | 结果 |
|---|---|
| `uv sync --locked` 与锁定依赖恢复 | 完成；39 个核心与开发依赖，锁文件未变 |
| `pnpm install --frozen-lockfile` | 完成；pnpm 11.13.1，锁文件未变 |
| `python -m ruff check apps/api scripts workers` | 通过 |
| `python -m pytest -q -ra -p no:cacheprovider --basetemp <本次独立目录> --cov=apps/api/app --cov-report=term-missing --cov-fail-under=80` | 237 通过、6 跳过；API 语句覆盖率 93.22% |
| `pnpm build:web` | 通过 |
| `pnpm lint:web`、`pnpm typecheck:web` | 通过 |
| `pnpm test:web` | 10 个测试文件、31 项测试全部通过 |
| `python scripts/validate_docs.py` | 通过；需求与计划编号定义唯一且范围一致 |
| `git diff --check` | 通过 |
| API `/health/ready` | 200，ready，memory |
| API `/api/v1/algorithms` | 六项均为 available |
| Web `/lab/demo` | HTTP 200 |
| 用户重新打开页面 | 用户确认“已重新打开，页面正常” |

能力接口返回：K-Means、DBSCAN、凝聚式层次聚类为 `full`；高斯混合模型、谱聚类、模糊 C-Means 为 `key_stages`。

测试使用项目 `.venv/Scripts/python.exe`。6 项跳过均为需要明确指定的一次性 PostgreSQL 测试数据库的集成用例。本次没有配置或迁移 PostgreSQL。Pytest 输出 90 条警告，主要涉及依赖弃用提示与测试 SQLite 连接释放；前端测试有现有 Vite 配置加载提示。这些警告没有使测试失败，本次未扩展为依赖升级或测试资源管理修复。

自动化浏览器复测受到旧连接错误页的协议限制，未完成更新后的浏览器截图与六算法逐一运行验证。用户手动重新打开后确认页面正常；本次报告不以该确认替代完整浏览器 E2E。更新前隔离工作树的六算法浏览器冒烟结果仍属先前阶段证据。

本次接口结果与备份复核快照保存在忽略目录 `clustering_outputs/local-sync-20261009-fc8edc8f/` 中的 `verification.json` 与 `api-capabilities.json`。

## 当前启动方式

服务已从更新后的 D 盘目录启动：Web 为 `http://127.0.0.1:3101/lab/demo`，API 为 `http://127.0.0.1:8000`，使用本地内存演示、Tutor Stub，关闭 Observer。

下次按默认端口启动时，在该目录打开一个 cmd 窗口：

```bat
cd /d D:\Projects\Clustering-Smart-Learning
pnpm dev
```

默认 Web 地址为 `http://127.0.0.1:3000/lab/demo`。启动前需先停止占用同一端口的旧服务，当前服务在其启动终端按 Ctrl+C 停止。实验页顶部的“实验算法”用于切换六种算法。内存实验在 API 重启后需要重新初始化。

## 审核与门禁结论

差异自检结论：原目录的版本问题已经修正，入口与主线能力目录一致，主线之外的修改范围为首页文案、README 和更新记录，没有发现本次补丁引入的阻断问题。原工作备份再次校验通过，锁文件无变化。

本次遵守任务边界确认、影响面检查、备份、锁文件复现、静态检查与本地回归要求。Git 操作为本地 stash 和创建、切换短期工作分支；没有执行关键代码提交、push、PR、合并、Tag 或发布。PR/CI/Owner 合入门禁与正式发布门禁仍按项目规范独立执行。

本次未完成独立代码审核、教师教育审核、非作者算法复现、PostgreSQL 候选环境验证、真实模型验证或 RC 验收；本地文件更新完成不代表整个项目已完成发布验收。

## 源代码管理列表整理（同日跟进）

用户截图显示 VS Code 列出 311 项变更，其中大量 `U` 文件位于 `.worktrees/task-022-review/`。检查发现 `.worktrees/` 没有被主仓库忽略，该目录保存多个任务的独立工作树和工作副本；截图对应的 review 副本未出现在当前注册工作树清单中。目录内没有被主仓库跟踪的文件。

已备份 `.git/info/exclude`，并仅在该本地 Git 配置中添加根目录规则 `/.worktrees/`。备份位于 `.git/local-sync-backups/scm-exclude-20261009-162251/exclude.before`，旁边的 `record.json` 记录原文件 SHA-256 和校验结果。没有修改共享 `.gitignore`。

验证：截图中的 review README 与 API 文件均命中新增忽略规则；主仓库 `git status` 不再列出 `.worktrees/`；更新前后的 HEAD、已跟踪文件变更列表相同，`git diff --check` 通过。工作副本、各分支和原资料目录均保留。当前业务代码、Next 自动生成文件、更新报告和 `聚类大创/` 仍按其原有状态显示。

本次为可回退的本地 Git 显示整理，没有运行额外业务回归测试，也没有 commit、push、PR 或发布操作。删除此次新增的忽略规则即可恢复原显示行为。
