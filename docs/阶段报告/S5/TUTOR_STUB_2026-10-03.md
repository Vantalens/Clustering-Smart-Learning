# S5 本地联调：Tutor Stub 与受控教学动作

日期：2026-10-03。范围：REQ-006、REQ-007；TASK-021～027 的本地实现切片。状态：`in_progress`，未提交、未 PR、未独立签署。

## 已实现

- 持久化模式 API-018～025：Conversation 所有权、Turn 幂等与实验版本冻结、审核状态片段检索、SSE 落库后续传、停止与重生成、教学动作确认和拒绝审计。建议确认只返回白名单动作，不调用实验写接口。
- Web Tutor 面板使用带 CSRF 的 fetch 流逐条验证公共 `TutorStreamEvent`；断线保留 Turn ID 与序号，创建回合在网络失败后复用幂等键。学生确认 K-Means 的 k 建议后只更新新实验草稿。
- 非 Stub Provider 的自由文本当前不展示；供应商抛错时由确定性 Stub 生成回答。千帆适配器保持关闭；测试中的 `approved` 片段仅为合成注入，不构成实际课程审核。

## 本地验证

| 检查 | 结果 | 边界 |
|---|---|---|
| API 全套 Pytest | 99 passed | SQLite `StaticPool` 与内存模式；不覆盖 PostgreSQL 锁与并发 |
| Web Vitest | 23 passed | 包含 SSE 分块、序号缺口、Turn 不匹配；不覆盖真实浏览器交互 |
| Ruff、ESLint、TypeScript、Next build | 通过 | 静态与生产构建，不等于视觉验收 |
| 文档编号 | REQ15/FLOW11/TASK48/TEST31 等检查通过 | 只检查编号与计划范围 |
| Alembic 空库探针 | 0001→0002→0001→0002 与 `alembic check` 通过 | SQLite；探针数据库无人数据，不等于生产回滚 |

## 未通过门禁与风险

- 50 条 Harness 基线、教育正确性独立审核、真实千帆账号/配额/成本、PostgreSQL 故障与事务测试、浏览器视觉/E2E、REV-001/002 和 TEST-022 均未完成。
- SSE 首次读取在事务中预生成并保存完整 Stub 事件，再按序输出；停止可取消尚未生成的 Turn，不能保证中途停止已完成的快速 Stub 回答。此边界需要在真实流式供应商阶段重审。
- `docs/开发计划/19_架构决策_ADR-009_Tutor_Stub与证据锚定.md` 仍为待审核提案；当前所有代码均在未提交工作树，未作为发布候选接收。
