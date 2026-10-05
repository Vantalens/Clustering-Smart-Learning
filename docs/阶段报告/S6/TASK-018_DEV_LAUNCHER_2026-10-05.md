# TASK-018 本地开发启动器修复记录

日期：2026-10-05（北京时间）
分支：`agent/task-011-workbench-e2e`；PR #18
范围：`scripts/dev.mjs` 的本地内存演示启动、参数转发和 Windows 子进程退出，不改变产品 API、数据库或 CI 测试环境。

## 复现与修复目标

- 原脚本在 pnpm 命令中额外传入 `--`。本机执行 `node scripts/dev.mjs --port 3100` 时，Next 把 `--port` 当成项目目录而退出，返回码 1；API 虽随当前终端退出，但指定端口启动路径不可用。
- Windows `shell: true` 将参数直接拼入命令行，Node 26 发出 DEP0190 警告；只杀外层 shell 也无法证明后代进程全部退出。修复目标是先限制可转发的端口和主机名参数，再用可追踪的命令进程启动服务，并在退出时终止由本启动器创建的进程树。
- 烟测须使用本工作树内的 pnpm/uv 缓存：默认启动与指定 Web 端口都要确认 API/Web 就绪，停止后核对所用端口无监听。不得关闭任务前已存在的服务。

影响面搜索：`rg -n "pnpm dev|scripts/dev.mjs|--port|hostname" README.md package.json scripts docs/开发计划 docs/阶段报告/S6`。调用链仅为根目录 `dev` 脚本 → 本地启动器 → uv API 与 pnpm Web 开发服务；不进入产品运行时或候选部署。

## 验证与剩余边界

| 检查 | 本机结果 |
|---|---|
| `node --check scripts/dev.mjs` | 通过；端口 0 与含命令分隔符的主机名均在启动服务前拒绝，退出码 2 |
| `node scripts/dev.mjs --port 3100` | API `127.0.0.1:8000/health/ready` 与 Web `127.0.0.1:3100/` 均返回 HTTP 200；Next 收到正确的 `--port 3100`，启动日志没有 DEP0190 |
| README 命令 `pnpm dev -- --port 3100` | API 与 Web `:3100/` 均返回 HTTP 200；结束本次 Next 子进程后，两项服务均无监听端口 |
| `node scripts/dev.mjs` | API 与 Web `:3000/` 均返回 HTTP 200 |
| 子进程异常退出清理 | 仅终止本次烟测的 Next 监听进程后，启动器以非零码退出，API 与 Web 均无监听端口；两轮结果一致 |
| 隐藏后台独立进程 | Next 因本机受限的漫游配置目录发生 `EXDEV` 后退出；启动器随之退出，已经启动的 API `:8000` 不再监听。这核对了不依赖 PTY 会话关闭的失败清理，未提供后台成功启动证据 |
| 静态检查 | 文档编号与 `git diff --check` 通过 |

当前 PTY 工具写入的 Ctrl+C 字符没有使 Windows 控制台会话退出，故普通交互终端中的 Ctrl+C 路径未获本轮实测证明。隐藏后台的 `EXDEV` 与本机 Next 配置写入有关，不能归为本脚本修复后的正常停止路径；它只提供异常子进程退出时 API 被清理的证据。本脚本只面向本地开发，不构成候选 HTTPS、PostgreSQL 或跨设备验收。Next 自动生成的未跟踪入口文件已清理，`next-env.d.ts` 的自动改写已恢复。
