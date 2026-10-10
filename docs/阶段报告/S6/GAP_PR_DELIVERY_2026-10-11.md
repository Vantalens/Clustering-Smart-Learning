# GAP-008～015 PR 交付记录

日期：2026-10-11（Asia/Shanghai）；状态：已提交评审，未合并或发布。

用户在工程交付后明确要求“交pr”，授权本轮提交、推送和 PR。已创建 [PR #34](https://github.com/Vantalens/Clustering-Smart-Learning/pull/34)，分支 `agent/gap-008-015-tutor-readiness`，目标 `main`；创建前已获取并确认主线基线 `4af31b24195892960dfbb162db253a2f413ee3ef`。已关联到当前 Codex 任务。

## 提交与影响范围

| 提交 | 可审查意图 |
|---|---|
| `e3b06d2` | GAP-008～015 契约、API-038～043 与需求映射 |
| `aa87b0c` | 内容审核/撤回、挑战持久化、测评 Tutor 锁、共享预算、合成删除、0007 迁移及边界测试 |
| `833e558` | 右侧当前帧 Tutor、挑战页面、实验身份校验和教学 E2E |
| `1ab7025` | 有界运行、历史回放投影、批量写帧、确定性领域优化及性能采样工具 |
| `8c48290` | 隔离本地运行、HTTPS 候选、评测/证据工具和 CI/恢复演练 |
| `fed186e` | 提交前本地证据、待审核材料和 Tutor 使用说明 |

后端内容状态、学习证据、测评 Tutor 锁与账本共享事务和迁移边界，回退须按整条用户路径执行，不能只撤销某个写入服务。回退代码前停止对应写入、保管新证据；有预算账本或删除证明时，迁移降级拒绝清空新增表。此次未迁移已有用户库或生产环境。

已有首页、Next 自动生成文件、Web AGENTS/CLAUDE、本地目录同步报告及 `聚类大创/` 材料继续保留在工作区。README 使用显式局部补丁暂存，工作文件摘要在暂存前后相同；原有启动说明改动未纳入 PR。README 的令牌变量名按实现修正为 `DEEPSEEK_MONTHLY_TOKEN_LIMIT`，默认值为调用上限 × 17,408。初版不可覆盖归档仍保留提交前说明，当前配置以仓库实现和 README 为准。

## 首次固定 PR 提交的 CI

[CI 38073992660](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/38073992660)对应 PR head `fed186e77d636d87ab9ff61c4d5548df6762ad7e`。Actions 的恢复报告记录 PR 合并测试提交 `ab4a61804f157989433dfa5b2f5b2bbb7f409f6a`，它没有合入 main。

| 门禁 | 实际结果 |
|---|---|
| docs | 通过，编号与计划检查通过 |
| api | 287 passed、8 skipped；覆盖率 92.29%，Worker 97.96%；Python 依赖审计和算法 demo 通过 |
| postgres | PostgreSQL 17.11 下 14 passed |
| recovery | 19 个原有表的行数/数据摘要一致，升级目标 `20261010_0007`，合成丢失行 0 |
| web | 进程管理 6 项、Vitest 32 项通过，类型/lint/构建和依赖审计通过 |
| e2e | 内存模式 8 passed、2 skipped；两个持久化场景在此模式按条件跳过 |
| e2e-postgres | 3 passed，无跳过，包含新增预测/解释/测评/Tutor 和刷新恢复路径 |
| secret-scan | 8 个 generic-api-key 命中：7 个已重新计算的源码 SHA-256，1 个固定无效登录测试；首次运行因此失败 |

补充提交的 `.gitleaksignore` 只登记这八个“历史提交 SHA + 文件 + 规则 + 行号”指纹，不按路径或规则豁免后续内容。七个摘要均与对应实际源码逐一重新计算相等；脚本命中是 `.invalid` 账号的固定无效密码。没有真实凭据进入提交。后续八项结果以 [PR Checks](https://github.com/Vantalens/Clustering-Smart-Learning/pull/34/checks) 为准；未把首次失败运行称为全绿。

## 审核和证据边界

代码自审覆盖所有权、来源/CSRF、可见帧/旧动作、测评锁、内容撤回、共享预算、迟到用量、删除重试及证据排除。Copilot 自动评审报告请求方额度不足，未执行代码评审；没有独立 reviewer 通过结论。真实教师、REV-001/002、研究实测、非作者复现、正式固定 main 候选和 Owner 放行继续开放。

[本地交付记录](./GAP_008_015_DELIVERY_2026-10-11.md)和 [不可覆盖归档清单](./evidence/GAP_2026-10-11/manifest.json)保留提交前分支、dirty、相关源码快照和合成证据。其 sourceTreeDigest 不能代替本 PR 提交身份；没有为 PR 改写旧归档、追认人工签署或把候选门禁标记为合格。完整 REQ 验收仍为 0 done，本 PR 未创建候选 Tag、合并或生产发布。
