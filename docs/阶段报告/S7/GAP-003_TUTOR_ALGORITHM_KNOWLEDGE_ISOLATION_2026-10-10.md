# GAP-003：Tutor 六算法知识节点隔离

状态：实现、本地定向验证和自审完成，待用户确认后再进入 GAP-004。
基线：`main` `4af31b24195892960dfbb162db253a2f413ee3ef`。
源分支：`agent/tutor-gap-001-007`；目标分支：`main`；关联需求：REQ-006；任务：TASK-GAP-003。

## 范围与验收

本阶段只修复同一学习会话切换算法后 Tutor 仍可能使用 K-Means 知识片段的问题。不修改学习证据闭环（GAP-004）、会话恢复（GAP-005）或教学动作身份（GAP-007）。

- TEST-GAP-003-A：六种实验算法都有唯一且存在于课程目录的主知识节点。
- TEST-GAP-003-B：Turn 的 `knowledgeNodeId` 由冻结实验算法决定，不使用学习会话初始节点。
- TEST-GAP-003-C：每种算法仅引用其目标节点中已审核的内容，不能引用另一算法节点。
- TEST-GAP-003-D：目标算法没有审核内容时保持空引用并使用当前帧事实降级，不回退到 K-Means 或其他算法。
- TEST-GAP-003-E：映射、算法和节点集合受自动测试约束，新增算法不能静默遗漏。

## 根因与修复

学习页当前从 `kmeans.assignment` 创建学习会话，而一个会话内可切换六种实验算法。旧 Tutor 锚点直接读取 `learning_sessions.knowledge_node_id`，所以 DBSCAN、层次聚类、GMM、谱聚类和模糊 C-Means 的 Turn 仍可能检索 K-Means 审核片段。

`learning.catalog` 现在集中维护算法到主知识节点的映射：K-Means→`kmeans.assignment`、DBSCAN→`dbscan.neighborhood`、凝聚式层次聚类→`agglomerative.linkage`、GMM→`gmm.responsibility`、谱聚类→`spectral.graph`、模糊 C-Means→`fcm.membership`。Tutor 创建 Turn 时根据指定实验行中的算法写入快照锚点，后续生成、停止、续传和重生成继续使用该冻结节点。

检索仍只接受 `approved` 且具有 `reviewed_by` 的精确节点内容。目标节点为空时不做相似名称或其他算法回退；Stub 仍可依据程序生成的当前帧事实回答，事实也不足时沿用既有明确降级。

## 质量与安全审核

- 教育正确性：算法内容边界显式化，防止把 K-Means 的中心/分配概念作为 DBSCAN、谱聚类等算法依据。
- 隐私：没有新增个人数据、外部调用字段或日志字段。
- 工具权限与模型输出：没有扩大 Provider、教学动作或实验写权限；既有事实与引用校验保持不变。
- 审计与复现：算法、知识节点、实验版本和帧继续冻结在 Turn 锚点；映射为代码级单一事实源。
- 成本：空内容不会触发跨节点扩大检索；没有增加模型调用次数。

## 本地验证

- 新增映射/检索定向用例：**9 passed**（包含六算法参数化用例、映射完整性、缺内容不回退，以及既有审核内容过滤回归）。
- Tutor 测试文件全量：**59 passed**。
- 定向覆盖率：`learning.catalog` **100%**、`tutor.service` **60%**；后者只统计本阶段筛选的 9 项用例，不作为全模块覆盖门禁。
- Ruff（本阶段 Python 变更文件）：通过。
- `git diff --check` 与文档编号检查：通过。

测试进程报告了既有 SQLite 连接 `ResourceWarning`，未导致测试失败；首次覆盖率命令因把文件路径误作为 coverage 模块名而没有采集数据，随后以 Python 模块名重跑并取得上述定向覆盖数据。未运行真实 PostgreSQL、HTTP TestClient、浏览器 E2E、真实 Provider 或教师内容审核，这些仍是后续 PR/CI 与验收门禁。

## 审核结论与剩余风险

本阶段自审未发现阻断问题。学习会话仍保留创建时的初始知识节点，用于学习入口和其他学习投影；Tutor 检索已与之解耦。当前目录映射只选择每种算法的主节点，尚未实现按帧阶段选择同算法内更细节点（例如 K-Means 更新或 DBSCAN 扩展）；这是内容设计扩展，不影响本 GAP 的跨算法隔离目标。

课程节点虽已存在，非 K-Means 算法的真实审核片段仍可能缺失；系统会安全降级，但“回答内容丰富度”需要教师内容审核后才能验收。

## RACI 与 Git

- Responsible / Executor：Codex。
- Accountable：项目 Owner。
- Consulted / Informed：刘可欣及团队维护者。
- 阶段角色：实现与自审完成，等待用户验收。
- Git：尚未提交、推送或创建 PR；GAP-001～003 当前都只存在于本地工作树。
