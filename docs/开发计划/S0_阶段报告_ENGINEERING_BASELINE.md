# S0 工程基线阶段记录

日期：2026-09-17  
release 基线提交：`81ed4ab`
PR #4 源分支：`codex/main-only-cleanup`；源提交：`b615184`
合并目标分支：`main`；PR：#4；当前合并提交：`090f978`
状态：Gate-1 已由项目 Owner 批准通过；遗留审计项待补

## 范围

本记录只覆盖最小工程入口和文档基线：Web、API、Worker、公共契约、环境模板、锁文件、CI 草案、文档编号检查和本地可复现启动入口。AI Tutor、外部模型、数据库、账号、行为分析、研究导出和 K-Means 业务运行时不在本次实现范围内。

## 文档审查结论

- 项目定位保持为“六类聚类算法的认知驱动教学平台”；K-Means 只是下一阶段优先实现的首个业务闭环，不是项目唯一范围。
- 已将目标架构、AI Tutor Harness 和历史计划案标注为目标设计或历史输入，避免把后续能力误读为 S0 已实现能力。
- 已清理项目事实源中的旧分支、旧提交、旧远端、额外代码索引工具和过期依赖版本引用。
- 通用开发标准中的默认模板仍保留原文，但标准入口已明确本项目使用 `main-only` 和静态影响面检查；通用模板不构成本项目当前事实。
- 已参考 CommercialCreditInvestigation 将项目协作策略统一为 `main` + 短生命周期 `agent/*` + PR/CI/Owner；本项目不设置 Reviewer 强制门禁，继续保留 `main` 的 CI 与基础保护，不引入额外代码索引工具。

## 环境

| 项目 | 实际值 |
|---|---|
| OS | Windows |
| Python | 3.13.9 |
| Node.js | 26.4.0 |
| pnpm | 11.13.1 |
| uv | 0.11.29 |
| FastAPI | 0.141.1 |
| Next.js | 16.3.5 |

## 实际验证

| 类别 | 命令或路径 | 结果 |
|---|---|---|
| 文档 | `uv run python scripts/validate_docs.py` | 通过；REQ 15、FLOW 11、TASK 48、TEST 31 定义和引用范围一致 |
| Python 静态检查 | `uv run ruff check apps/api scripts workers` | 通过 |
| 后端安装 | `uv sync --locked` | 通过 |
| 后端测试 | `uv run pytest --cov=apps/api/app --cov-report=term-missing` | 2 passed；API 覆盖率 93% |
| 前端安装 | `pnpm install --frozen-lockfile` | 通过；锁文件冻结安装完成 |
| 前端 lint | `pnpm lint:web` | 通过 |
| 前端类型检查 | `pnpm typecheck:web` | 通过 |
| 前端单元测试 | `pnpm test:web` | 1 passed |
| 前端构建 | `pnpm build:web` | 通过；`/`、`/learn` 静态生成，`/lab/[sessionId]` 动态路由生成 |
| API 真实启动 | `uv run uvicorn app.main:app --app-dir apps/api --port 8000` | 启动成功 |
| API 真实路径 | `GET /health/live`、`GET /health/ready` | 均返回 200；就绪响应明确 `mode=memory` |
| Web 真实路径 | `GET /`、`GET /learn`、`GET /lab/demo` | 均返回 200，页面标题存在 |
| Worker | `uv run python workers/observer/main.py` | 输出结构化禁用状态 |
| Compose | `docker compose -f infra/compose.yaml config` | 配置解析通过；仅包含 Web/API/Worker，无数据库服务 |
| 算法 | `python clustering_algorithms.py --demo` | 数值自检通过：K-Means ARI 1.0、DBSCAN 2 类、谱聚类 ARI 1.0、GMM 5 次、FCM 10 次 |
| 工作树 | `git diff --check` | 通过；仅有换行风格提示 |
| 敏感信息 | 对 `.env.example`、工程目录执行模式扫描 | 无真实令牌、连接串或密钥命中 |
| 影响面 | `rg` + 静态调用关系检查 | 已执行；未使用额外代码索引工具 |
| JavaScript 依赖审计 | `pnpm audit --audit-level high` | 通过；无已知高危漏洞 |
| Python 依赖审计 | `uv run --with pip-audit==2.9.0 pip-audit --strict --cache-dir .pip-audit-cache` | 通过；无已知漏洞，pytest 已固定为 9.0.3 |
| GitHub CI | PR #4、PR #5 的 `docs`、`api`、`web`、`secret-scan` | 通过；远端检查记录已归档 |

## 非阻断环境噪声

算法自检在 Windows 下输出 joblib 无法读取物理核心数、scikit-learn/MKL 小数据集内存泄漏提示，以及谱聚类图不完全连通提示；数值自检仍通过，当前记录为非阻断环境噪声。

## 未完成和风险

- Gate-1 已由项目 Owner 批准通过，放行 TASK-004 公共 Schema 和 TASK-006 K-Means 确定性运行时开发；REV-001/REV-002 的正式评分和文档评审签署尚未实际完成。
- 远端默认分支、`main` 分支保护和 CI 运行链接已验证；干净环境第二次复现尚未验证，继续作为后续审计项。
- 检查覆盖率目标为 80%；当前只对 API 骨架取得 93% 覆盖率，不能代表全项目覆盖率。
- `pnpm` 安装期间 Next 生态包存在网络请求延迟；最终冻结安装已通过。
- 本阶段没有启动数据库，也没有声明跨进程或跨设备实验恢复能力。

## Owner 决策

2026-09-17，项目 Owner 尧望批准 Gate-1 通过，允许进入 TASK-004 公共 Schema 和 TASK-006 K-Means 确定性运行时开发。远端 CI、`main` 分支保护已验证；干净环境第二次复现和 REV-001/REV-002 正式签署仍未验证，保留为后续审计项。

本阶段基线已于 2026-09-17 通过 PR #4 合入 GitHub `main`；PR 的 docs、api、web 和 secret-scan 检查均通过。后续状态以 `main` 和新的短生命周期工作分支为准。
