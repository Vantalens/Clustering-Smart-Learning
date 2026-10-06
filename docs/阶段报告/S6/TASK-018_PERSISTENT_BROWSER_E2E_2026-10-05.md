# TASK-018 持久化浏览器 E2E 扩展记录

日期：2026-10-05（北京时间）
分支：`agent/task-011-workbench-e2e`；PR #18
关联：REQ-001、REQ-005、TEST-001/008/009。此任务仅扩展自动验收，不改变账号、事件或实验公共接口。

## 影响面与预期验收

- 在原内存浏览器作业之外增加隔离的 PostgreSQL 作业，使用临时库、现有 Alembic 迁移、合成 `.invalid` 邮箱和 Edge。Web 与 API 在本地使用相同主机名、不同端口，使本站 CSRF Cookie 可被页面读取；不把该开发拓扑当作候选 HTTPS 同源代理的验证。
- 浏览器路径为注册、创建会话、初始化实验、确认首个事件落库、离线打开指标以生成语义事件、恢复网络、等待队列清空、重复提交同一事件并按事件 ID 核对回放中恰好一条记录，再从隔离的第二浏览器上下文登录并恢复同一实验。
- 新用例只运行在 PostgreSQL 作业中；原内存作业继续运行演示工作台。失败报告与轨迹上传为单独工件。
- 影响面搜索：`rg -n "test:e2e|TEST-008|events/batch|nextEventSequence|PERSISTENCE_MODE|PUBLIC_SITE_URL" .github playwright.config.ts tests/e2e apps/web apps/api docs/开发计划`。调用链为 CI 临时库 → Alembic → FastAPI/Web 开发服务 → Playwright → 已有账号、实验、事件与回放 API。

## 证据与边界

开发者本地已通过文档编号检查、CI YAML 语法解析、Web lint 与类型检查、Playwright 配置及所有 E2E 用例的 TypeScript 检查、两种模式的用例发现，以及 `git diff --check`。内存模式仍发现原有 8 条用例；PostgreSQL 模式仅发现新增持久化用例。本机没有在真实 PostgreSQL 中执行该浏览器用例，结果须以新 CI 作业为准。

当前不能据此声称 TEST-008/009 通过：浏览器页面隐藏时长、独立候选 HTTPS 同源代理、真实跨设备网络、带数据恢复、非作者复现仍待验收。所有账号与事件均为合成数据。
