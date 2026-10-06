# 六类聚类算法终止语义与边界测试报告（阶段 2）

日期：2026-10-06

分支：`agent/task-042-algorithm-acceptance`

基线：`origin/main` / `12ff28f32345d83b30b804d66faff5d71cef4ec6`

状态：阶段 2 已完成；等待用户确认后再进入下一阶段

## 1. 阶段目标与边界

- 目标：关闭阶段 1 的 ALG-REV-001、ALG-REV-003 和 ALG-REV-004，确保达到最大迭代次数时不会在算法事实帧中宣称收敛，并补齐关键参数、随机种子、数值溢出和平局规则测试。
- 关联：REQ-004、REQ-014、REQ-015；TEST-004、TEST-025、TEST-028。
- 主模块：GMM、模糊 C-Means 和六类算法测试；跨模块只同步 TypeScript 帧守卫和算法 API 回归。
- 不在本阶段：不处理谱聚类跨 OS/BLAS 稳定性，不修改对照案例、课程内容、持久化模型或依赖声明，不执行候选 P95 和教师审核。
- RACI：刘可欣为算法责任人；AI 执行修复与验证；尧望负责后续代码审核/合并判断；指导教师的教育审核仍为独立门禁。
- 回滚：恢复两个算法 complete 帧和 TypeScript `completed` 守卫，并删除本阶段新增测试即可；无数据库或配置迁移。

## 2. 实现与契约结论

### 2.1 收敛事实

- GMM 和模糊 C-Means 的 complete 帧现在仅在 `terminationReason == "tolerance"` 时返回 `converged=true`。
- 达到 `max_iterations` 时仍是 terminal complete 帧，但 `converged=false`。
- TypeScript 守卫同步强制：`tolerance` 对应已收敛，`max_iterations` 对应未收敛；矛盾组合会被拒绝。
- `RunExperimentResponse.converged` 暂时保留既有“本次 run 已到终态”的兼容语义；数值收敛事实由最终帧 `payload.converged` 表达。API 回归明确检查 `frame.terminal=true` 且 `payload.converged=false`。该历史命名不用于教学文案，后续若重命名应作为独立公共 API 迁移处理。

### 2.2 测试补齐

- K-Means 平局测试改为手动中心和等距点，实际断言最小中心 ID `c1` 获胜。
- GMM 补充最大迭代、k、迭代上限、负 tolerance、非法 seed 和数值溢出。
- 谱聚类补充 k、迭代上限、非法 seed 和数值溢出。
- 模糊 C-Means 补充最大迭代、k、迭代上限、负 tolerance、非法 seed 和数值溢出。
- API 补充 GMM/FCM 最大迭代终止的最终帧语义。
- Web 契约补充合法/非法的 `max_iterations` 与 `converged` 组合。

## 3. 测试驱动证据

修复前先执行新增测试：Python 42 项中 2 项失败，分别命中 GMM 和 FCM 的错误收敛标记；Web 契约 6 项中 1 项失败，命中守卫不接受“终止但未收敛”。修复后结果如下：

| 检查 | 结果 |
|---|---|
| 六类算法定向 Pytest + 覆盖率 | 54 passed；算法目录 94% |
| 算法 API 定向回归 | 10 passed；2 个现有弃用警告 |
| API 全量回归 | 149 passed，3 skipped；整体 92% |
| Web Vitest 全量 | 10 个文件、31 项通过 |
| TypeScript `tsc --noEmit --incremental false` | 通过 |
| ESLint | 通过 |
| Ruff | 通过 |

本地 `.venv` 原先缺少 SQLAlchemy、Alembic 和 Psycopg；按 `pyproject.toml` 已锁定版本补齐运行依赖后完成 API 验证，没有修改项目依赖声明。前端 `node_modules` 曾因受限安装尝试不完整，随后使用现有锁文件执行 `pnpm install --frozen-lockfile --force` 恢复；锁文件和其他仓库跟踪文件未改变。

## 4. 审核发现状态

| 编号 | 状态 | 结论 |
|---|---|---|
| ALG-REV-001 | closed | GMM/FCM 最大迭代不再宣称收敛，Python、API、TypeScript 三层回归已覆盖 |
| ALG-REV-002 | open / P1 门禁 | 谱聚类重复特征子空间的跨 OS/BLAS 稳定性不属于本阶段，继续阻止六算法整体签署 |
| ALG-REV-003 | closed | K-Means 平局规则已有真实断言 |
| ALG-REV-004 | closed（本阶段范围） | 关键阶段算法主要配置、seed、溢出和终止语义已形成对称回归；极端性能仍单独验收 |

## 5. 阶段代码审核

- 正确性：终止与数值收敛已经在帧层分离；没有改变算法数值计算或随机路径。
- 健壮性/鲁棒性：关键参数、seed 和数值溢出测试增加，错误码路径稳定；谱跨环境问题仍明确保留。
- 安全/隐私：无用户数据、权限、日志或外部模型变更。
- 性能：新增逻辑为常量布尔判断，不改变复杂度；本阶段未形成候选 P95 证据。
- 可维护性：Python 和 TypeScript 使用同一终止规则；API 顶层历史字段命名已记录但未在本阶段做破坏性迁移。
- 可测试性：算法覆盖率由阶段 1 的 92% 提升至 94%，完整 API 覆盖率为 92%。
- 用户体验/教育正确性：最大迭代不再显示为“满足收敛条件”；其他算法指标边界未改变。

## 6. 未覆盖风险与 Git 状态

- 跨操作系统/BLAS 的谱聚类确定性仍未关闭，是进入整体算法验收前的 P1 门禁。
- 3 项 PostgreSQL 测试因本机无服务而跳过；本阶段无数据库变更。
- 全量 API 测试保留现有 SQLite `ResourceWarning`、Starlette/httpx 和 Alembic 弃用警告；本阶段未扩大为依赖升级或连接治理任务。
- Web 测试仍有现有 Vite native config loader 警告。
- 尚未执行候选环境 500 点 P95、浏览器真实路径和指导教师审核。

本阶段修改尚未提交、推送或创建 PR。关键提交须在用户确认提交范围、验证结果和剩余风险后执行。
