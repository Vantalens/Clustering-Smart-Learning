# TASK-038：Next.js Image Optimization 公告处置

状态：本地验证通过，独立 PR 与 CI 待执行；项目 Owner 已批准限定范围升级。日期：2026-10-08。
基线：`main` `a2ca330`；关联 PR #14、PR #26、发布前高危漏洞为零门禁。

## 触发与影响

PR #14 `aaa90dc` 的 [CI 37706423728](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37706423728) 中，`web` 在 `pnpm audit --audit-level high` 检出 `next@16.3.6` 的 [GHSA-cjq9-62q9-8jv4](https://github.com/advisories/GHSA-cjq9-62q9-8jv4) 后失败；其余六项作业通过，新增 PostgreSQL 浏览器高亮路径已在 `e2e-postgres` 通过。GitHub 已审核公告列出受影响范围 `>=16.0.0 <16.3.8`、修复版 `16.3.8`；[官方 v16.3.8 发布记录](https://github.com/vercel/next.js/releases/tag/v16.3.8) 同时列出该 SSRF 修复。

公告说明风险需要允许列表中的远程图片 URL；当前 `apps/web/next.config.ts` 未配置 `images.remotePatterns`，据此推断当前配置没有公告所述的直接可利用前提。这不改变 CI 审计失败和候选环境高危漏洞为零的门禁要求。

## 最小变更与验证

- 将 Web 直接依赖 `next` 从 `16.3.6` 升至 `16.3.8`，仅允许相应 `@next/env` 与平台 SWC 包同步升级；保留现有 `sharp@0.35.5` 覆盖及其他依赖版本。
- 把既有 Next 开发工具下拉框补丁从 `patches/next@16.3.6.patch` 迁移到 `patches/next@16.3.8.patch`，切换 `pnpm-workspace.yaml` 映射，并移除不再引用的旧补丁。新补丁已针对官方 npm `next@16.3.8` 包执行 `git apply --check`；这只证明补丁可应用，不证明运行效果。
- 使用仓库固定 pnpm 11.13.1 生成锁文件；差异仅含 `next`、`@next/env` 和对应平台 `@next/swc` 的 16.3.6→16.3.8 变更及补丁哈希。`pnpm install --frozen-lockfile --store-dir .pnpm-store` 通过；`pnpm audit --audit-level high --store-dir .pnpm-store` 报告 `No known vulnerabilities found`。不指定本地存储时，本机 pnpm 因全局 SQLite 文件无法打开而失败，属于工具环境限制。
- Web 31 项测试、lint、类型检查及 Next.js 16.3.8 生产构建通过；本地 Edge 浏览器 E2E 8 项通过、1 项按现有条件跳过，覆盖六算法工作台、响应式、版本冲突、断网恢复与 500 点运行。500 点初始化 967 毫秒、运行 7364 毫秒，仅为本机本次观测。文档编号检查和 CI 同范围 Ruff 检查通过；API 与 PostgreSQL 集成仍以 PR 的 CI 为准。
- 安全 PR 合入 `main` 后，将新主线同步到 PR #14、#26，重新运行各自 CI，再按评审与保护规则合并。

回退：撤销本任务 PR，恢复原版依赖、锁文件和补丁映射；若公告或审计仍阻断，保留门禁失败状态，不以豁免充当修复。
