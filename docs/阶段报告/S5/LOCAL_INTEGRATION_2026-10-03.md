# S5 本地集成记录：账号、六算法与实验工作台

状态：开发者本地自检通过；未形成发布候选，未通过独立评审与发布门禁。日期：2026-10-03。

## 范围与实际实现

- `agent/task-005-persistence-auth` 工作树接入 PostgreSQL 候选模式的账号、Cookie/CSRF、Alembic 初始模型、所有权、实验命令与不可变帧事务、会话事件批收、游标回放和最近会话读取。当前 PostgreSQL 模式的启动条件会检查迁移版本；内存模式保留给隔离测试与本地演示。
- 将 S3 K-Means 工作台和 S4 DBSCAN、凝聚式层次聚类及 TASK-045 三种关键阶段引擎并入本地联调。六算法均通过 API-013～016、029 和快照读取 API-033；Web 提供算法选择、专用参数、二维画布与阶段证据。K-Means 支持手动中心，五算法均有回放时间轴。
- 账号与会话绑定的事件队列保存已确认实验操作，断网时保留未确认事件；服务端按 `eventId` 和会话序号去重。跨设备读取最近会话与实验快照；跨算法启动时沿用最近实验的数据集。
- 三种关键阶段算法的 Python 领域输出与 TypeScript 帧守卫共用 `packages/contracts/fixtures/key-stage-frames.json`。十二类误概念仅在课程矩阵中登记；24 个对照案例与教育审核尚未交付。

## 本地验证

| 检查 | 结果 | 边界 |
|---|---|---|
| `pytest apps/api/tests -q` | 94 项通过、2 条已知警告 | SQLite 内存库与 FastAPI TestClient；不验证 PostgreSQL 行锁、跨进程并发或备份恢复 |
| Web Vitest | 20 项通过 | 契约、账号传输、离线事件队列；非浏览器 E2E |
| Ruff、Web ESLint、TypeScript | 通过 | 静态检查 |
| Next.js 生产构建 | 通过 | 构建成功；未进行真实浏览器视觉检查 |
| 文档编号、`git diff --check` | 通过 | 编号完整；Git 报告两个文件的 LF/CRLF 提示，无空白错误 |
| 初始迁移 SQLite 空库演练 | upgrade→downgrade→upgrade 与 schema drift 检查通过 | 仅空库，不代表高风险真实数据迁移已获准 |

以上覆盖的是当前本地代码。原 S2 覆盖率不能迁移为本阶段覆盖率；本阶段尚未重算全产品覆盖率，也没有填报教学效果、真人评价或 500 点 P95。

## 开发者审核与未解决风险

已按模块检查所有权过滤、CSRF/Origin、刷新凭据轮换、幂等响应、版本冲突、命令/帧恢复、六算法专用参数和停止阶段。直接 HTTP 与服务测试覆盖 401、403、404、409、422、重复请求、事务回滚及乱序事件。此为作者自检，不替代 REV-001/REV-002、TEST-022、教师内容审核或 Owner 评审。

当前最大缺口是 Tutor Stub 与 50 条 Harness、对照案例及程序核验、掌握/挑战/无辅助测评、研究授权与删除导出、真实 PostgreSQL 并发和备份恢复、跨端 E2E、正式压测及独立签署。多设备离线事件序号冲突会保留本地队列并提示错误，尚无用户可执行的自动合并或逐项处理流程。候选模式不应在这些缺口关闭前部署。

## Git 与门禁

此记录仅在本地 `agent/task-005-persistence-auth` 工作树；`agent/task-011-kmeans-workbench`、`agent/task-044-density-hierarchy`、`agent/task-045-key-stage-algorithms` 源工作树保留供差异审查。未 commit、push、创建 PR、执行 CI、合并 `main` 或创建 RC Tag。`聚类大创/` 位于根工作树且未修改。关键代码提交、依赖升级和数据库迁移在具体差异审查后按 `AGENTS.md` 取得授权；正式上线不在本轮。
