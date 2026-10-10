# GAP-008～015 教育、研究与独立验收交接包

日期：2026-10-10（Asia/Shanghai）。用户确认当前没有教师审核或签署材料。本包提供待审核材料和可执行工具；所有真人审核、研究批准与独立签署保持未完成。

## 教师审核

[待审核内容包](./TEACHING_CONTENT_REVIEW_2026-10-10.json)包含九个知识点片段、十二类误概念的二十四个固定对照任务、预测问题、预期结构化结论、评分量规及内容摘要。逐项核对控制变量、反例、算法终止语义、概率与隶属度区别、谱基不唯一、证据不足和题目措辞；审核人需要亲自运行或复核程序真值。正文与量规审核不能由程序验证代替。

审核完成后，保存一个新文件，删除 `reviewInstructions`，把 `status` 改为 `approved`，选用新的 `releaseId`，逐项填写真实 `reviewerId`、`reviewerName`、带时区的 `reviewedAt`、`reason` 和该项 `contentHash`。任何内容、案例或量规修改后都须重算摘要并重新审核。待审核、未来日期、缺失理由、摘要不一致、重复编号均被导入器拒绝。操作示例中的文件名只表示实际审核文件的位置，不是审核记录。

```powershell
uv run python -m scripts.teaching_content --export-review .report_work/review-new.json
uv run python -m scripts.teaching_content --import-file .report_work/teacher-approved.json --actor <实际操作人>
uv run python -m scripts.teaching_content --retire <实际版本ID> --actor <实际操作人> --reason <撤回理由>
```

上述导入/撤回针对已有真实环境时，须先取得相应变更批准。本轮只向新建隔离库导入 `synthetic-course-v1`；它没有教师身份记录，也不会成为 approved Tutor 资料。撤回阻止新任务及新评分，已生成证据被标记失效并重算规则投影；原答案及审计保留。撤回清理可重试。已有历史 Tutor 消息作为当时的版本记录保留，新生成回答会重新检查片段状态。

## 研究冻结与执行

沿用 [创新研究方案](../../开发计划/15_创新研究方案_INNOVATION_PLAN.md)和[研究治理计划](../../开发计划/12_研究与数据治理_RESEARCH_DATA_PLAN.md)。先由教师冻结误概念标签、负例、证据充分性、引用真值和评分量规，再按参与者及题目模板同时隔离训练集/测试集。三个条件必须使用相同的留出样本：`dialogue`、`dialogue_state`、`dialogue_state_behavior`。保存固定模型、提示、内容版本、原始预测、拒答、错误样例及摘要，不能事后只保留正确输出。

[评测输入空模板](./INNOVATION_EVALUATION_TEMPLATE_2026-10-10.json)不含预测结果。每行包括 `sampleId`、`participantId`、`templateId`、`split`、`condition`、`label`、`prediction`、`citationIds`、`validEvidenceIds`、`evidenceSufficient`；使用不含真人身份的稳定代号。标签为 `MC-01`～`MC-12` 或 null，预测为同一集合；`evidenceSufficient` 必须为布尔值。

```powershell
uv run python -m scripts.evaluate_innovation .report_work/measured-evaluation.json --output .report_work/evaluation.json
```

评测器报告十二类宏 F1、逐类支持与错误、负例误报、引用正确率、证据不足时的拒答率。缺少类别、负例或引用的指标不得解释为完整验收；不合格拆分或三条件样本错位会报错。`--allow-synthetic` 只用于明确标记的合成统计演练。离线诊断指标始终不建立学习效果结论。

可用性预测试计划为 8～12 人，需先获准招募和实际知情同意；记录题目理解、对照操作、完成时间、提示使用、负荷及评分者一致性。再冻结正式样本量和分析方法，执行无辅助迁移与约七天保持测验。当前未招募、未做真人预测试、未完成三条件实测，未产生有效性或因果效果结论。

## 删除、保留期和恢复

合成删除 CLI 要求明确账号 UUID 白名单、`--confirm-synthetic`、本地环境与私有 `DELETION_AUDIT_SALT`。执行器删除账号、凭据、实验、事件、对话、挑战及学习投影；保留不含邮箱/文本/数据集的 HMAC 删除证明与最小调用账本。它拒绝非 `.invalid` 账号。已登记导出被撤销，只有管理目录中名称及 SHA-256 匹配的文件会清理。

```powershell
uv run python -m scripts.execute_synthetic_deletion --allow-user-ids <合成UUID列表> --confirm-synthetic --request-id <请求UUID> --restore-exclusions .report_work/restore-exclusions.json
uv run python -m scripts.execute_synthetic_deletion --allow-user-ids <合成UUID列表> --confirm-synthetic --retention-days <明确的合成演练天数>
uv run python -m scripts.execute_synthetic_deletion --allow-user-ids <恢复库中的合成UUID列表> --confirm-synthetic --apply-restore-exclusions .report_work/restore-exclusions.json
```

恢复排除须在恢复库对外启用前执行，使用原 HMAC salt；摘要不匹配、白名单以外或真实账号不会被处理。保留期参数用于合成演练，不成为真实数据政策。真实数据、备份物理保存期限、加密、依法保留审计和双人复核需研究治理审核后另行开放。

## 独立验收与发布

[待签署记录](./GAP_PENDING_REVIEWS_2026-10-10.json)保留教育审核、研究治理、REV-001、REV-002、非作者复现、固定候选 E2E/P95/恢复/观测/安全检查的空记录。非作者须在同一候选 SHA 的干净环境中完成两次各不超过 30 分钟的复现，实际登记操作者、日期、运行时间、问题及结论。

```powershell
uv run python -m scripts.evidence_bundle --check-manifest <证据manifest.json> --reviews <实际签署记录.json>
```

检查器拒绝脏工作树、非 main 候选、缺失或不同 SHA 的记录。它只核验记录字段与关联关系，实际签署真实性和最终放行仍由责任人确认。本轮本地自测、同机 Edge/Chrome 与合成 HTTPS 演练均不代替独立签署、真人跨设备、代表性备份容量或发布候选验收。

CI 工件保留期调整为 90 天；本轮安全证据另存 SHA-256 清单和不可覆盖 ZIP。团队在工件到期前将同一摘要包移交批准的长期存储，并由独立接收人核对摘要。仓库中的本地归档不等于已经完成外部保管或发布。
