# TASK-038：sharp 高危公告与 Web CI 修复

状态：本地验证通过，待 PR/CI 与独立复核；版本：v0.2.0；日期：2026-10-07。
基线：`main` `71b3038d1d511be857e42cf96db32b82d74b13b4`；关联 REQ-012、TEST-020、TASK-038。

## 故障证据

[PR #14 的 CI 37566139753](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37566139753) 在提交 `a39e4e0` 上，`docs`、`api`、`postgres`、`e2e`、`e2e-postgres`、`secret-scan` 六项成功，`web` 在 `pnpm audit --audit-level high` 失败。日志指出 `apps__web>next>sharp` 锁定 `sharp@0.35.4`，匹配 GHSA-wq5f-xc86-pv6w；其余 Web 构建步骤因审计失败未执行。这个故障来自现有 `main` 的传递依赖，不能将六项成功写成 PR 全绿。

[GitHub 已审核公告](https://github.com/advisories/GHSA-wq5f-xc86-pv6w) 标记 `<0.35.5` 受影响、`0.35.5` 已修复；[Next.js 16.3.6 的包清单](https://github.com/vercel/next.js/blob/v16.3.6/packages/next/package.json) 将可选 `sharp` 约束为 `^0.35.4`，允许解析到 `0.35.5`。[sharp v0.35.5 发布记录](https://github.com/lovell/sharp/releases/tag/v0.35.5) 指向更新后的 libvips 预编译包。

## 提交范围与回退

在 `pnpm-workspace.yaml` 追加 `sharp@<0.35.5 → 0.35.5` 版本覆盖，并用固定 pnpm 11.13.1 重新生成 `pnpm-lock.yaml`，保留 Next.js 16.3.6 与现有 Next 补丁。锁文件差异仅涉及 sharp 主包、配套 `@img/sharp-*` 二进制包升级到 0.35.5，以及 `@img/sharp-libvips-*` 升级到 1.3.4；未改变其他依赖、工作区 importer 或补丁。回退为撤销这两文件的变更，恢复原锁文件。

这是原生图像处理依赖升级。用户已按 `AGENTS.md` 明确批准限定范围的升级、验证与独立 PR；公告本身不能代替应用兼容性测试。

## 验收

1. 已用仓库固定 pnpm 11.13.1 生成锁文件；冻结安装成功，`pnpm audit --audit-level high` 返回 `No known vulnerabilities found`。
2. 本地 Web lint、类型检查、31 项单元测试和生产构建通过，Next 16.3.6 补丁仍在锁文件和生产构建中。首次构建因本机工作区外 AppData 写入被沙箱拒绝；设置与 CI 一致的 `CI=true`、`NEXT_TELEMETRY_DISABLED=1` 后构建通过。
3. 在 Linux CI 运行浏览器与 PostgreSQL 浏览器作业，覆盖工作台、账号及 Tutor 基本路径。若图像优化有运行时使用，补充对应路径验证。
4. 本安全修复作为独立短期 PR 交付；合入 `main` 后将最新主线同步到 PR #14，并按新 SHA 重跑全部七项 CI。合并与独立安全复核仍由相应 Owner/Reviewer 完成。
