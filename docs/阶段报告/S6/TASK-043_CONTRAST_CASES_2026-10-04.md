# S6 TASK-043：固定误概念对照案例与离线程序核验

日期：2026-10-04，CI 证据更新于 2026-10-06。状态：PR #16 的提交 `2fe67e8` 已完成开发者合成验证和七项 CI；后续提交以各自最新 CI 为准。全部教学内容待审核，尚未进入学生路径。关联：REQ-014/015、FLOW-011、TASK-042/043/046、TEST-026/027/028/029/031。

## 边界与实现

- 依据[课程与实验矩阵](../../开发计划/16_课程与实验矩阵_CURRICULUM_MATRIX.md)中的 MC-01～12，每类建立 A/B 两个不同合成案例，共 24 个。案例原始定义在 `apps/api/app/contrast/cases.py`，包含两侧算法、点、配置、种子、数据版本、单一变化因素、控制变量、预测问题和解释量规草稿。状态全部为 `pending_review`。
- [ADR-014](../../开发计划/24_架构决策_ADR-014_固定对照案例与程序核验.md)限定了权限和验收边界。`verify.py` 对每侧运行现有确定性算法，核验控制变量和误概念专用数值关系，输出双侧配置摘要、551 个帧摘要及证据字段；`python -m scripts.export_contrast_cases --full` 可导出供审核的完整 JSON 清单。跨算法案例只比较显式登记的外部合成任务真值或指标适用范围，不把 SSE、合并距离、对数似然及隶属度混为一项分数。
- 固定案例当前只有离线 Python 入口，没有 API、数据库写入或 Tutor 检索入口。每帧摘要是离线重放核对值，不是持久化 `ExperimentFrame.frameId`；正式对照路径仍须实现本人实验版本绑定、两侧不可变快照、确认后的预测/解释和评分记录。

## 可程序核验的案例结果

| 误概念 | A 结果 | B 结果 | 程序检查的实际边界 |
|---|---|---|---|
| MC-01 | 同数据两种初始化 SSE 为 1/16 | 4/36 | 两侧均收敛，未宣称全局最优 |
| MC-02 | 中心分组一致率约 0.484，密度分组 1 | 同为约 0.484/1 | 仅对固定同心环外部分组真值 |
| MC-03 | 改 `eps` 后 2 个点状态变化 | 改 `minSamples` 后 3 个点变化 | 核心/边界/噪声状态 |
| MC-04 | 保留 1 噪声点，其余 3 点不变 | 同左 | “噪声”是算法结果，不代表数据错误 |
| MC-05 | 3 次合并相同，切割 2/3 簇 | 5 次合并相同，切割 2/3 簇 | 同一完整树的两种切割 |
| MC-06 | 合并距离 2，SSE 4 | 距离 3，SSE 9 | 两个定义分别重算，不跨指标排名 |
| MC-07 | GMM 最大责任度变化约 0.599 | 约 0.481 | 责任度和为 1 且有非二值归属 |
| MC-08 | 首轮 E 步最大责任度变化约 0.031 | 约 0.305 | 初始均值相同，协方差不同 |
| MC-09 | 邻居数变化，边数 2→5 | 核宽度变化，边数仍 2 但权重变化 | 原始距离与图边权分别重算 |
| MC-10 | 凸形双簇两算法一致率均为 1 | 双环中心法约 0.484，谱法 1 | 只针对固定几何和外部分组真值 |
| MC-11 | 边界点两侧最大隶属度均约 0.5 | 约 0.841/0.538 | 隶属度归一化且非硬标签 |
| MC-12 | DBSCAN 2 簇、1 噪声点 | 同左 | K-Means 有 SSE；DBSCAN 不伪造 SSE |

“一致率”只是固定合成点对与预设分组的一致比例，不是学生学习效果、一般算法性能或统计置信度。案例的教学提问、误概念判据和评分量规尚未由教师确认。

## 验证证据

在 `agent/task-043-contrast-cases` 独立工作树、合并后 `main` 提交 `1461a49e8d83e71fefe6b7315be780dd9ae83370` 基线上，使用 TASK-031 隔离工作树中已经从锁文件安装的 Python 环境运行。PowerShell 复现命令如下：

```text
$taskPython = 'D:\Projects\Clustering-Smart-Learning\.worktrees\task-031\.venv\Scripts\python.exe'
$taskRuff = 'D:\Projects\Clustering-Smart-Learning\.worktrees\task-031\.venv\Scripts\ruff.exe'
& $taskPython -m pytest apps/api/tests/test_contrast_cases.py -q --basetemp=.pytest_task043 -p no:cacheprovider
& $taskPython -m pytest apps/api/tests -q --cov=apps/api/app --cov-report=term --cov-fail-under=80 --basetemp=.pytest_task043_full -p no:cacheprovider
& $taskRuff check apps/api scripts workers
& $taskPython scripts/validate_docs.py
& $taskPython -m scripts.export_contrast_cases --full
```

定向 5 项通过；API 全量 119 项通过，整体覆盖率 92.20%，对照案例目录 100%、核验器 97%；Ruff 与文档编号检查通过。测试每例两次重算、确认 12 组 A/B 不重复、六算法均覆盖、控制变量和帧摘要可复现，并注入额外参数、变动数据、不完整真值和错误 SSE 验证拒绝。完整 JSON 导出解析为 24 例，审核状态仍为 `pending`。未做真实 PostgreSQL、浏览器双侧回放、教师审核、量规试评或真实学习者测试。

## 审核结论与下一步

开发者本地检查支持“24 个固定合成案例可由现有算法程序核验”，不支持“24 个教学案例已验收”。指导教师须逐例审核问题、事实和解释量规；刘可欣等非作者须复核数学与数值边界。通过审核后，再实现 API-030/031 的所有权、来源帧/事件、实验版本、幂等与失败回滚，并执行双侧持久化回放和浏览器预测—运行—解释 E2E。真实研究或教学效果结论仍需独立审批与证据。

## 2026-10-05：谱聚类摘要评审问题修复

PR #16 的评审指出，直接哈希谱嵌入原始坐标会将等价的特征向量基底旋转误判为不同结果。原 `contrast-check-v1` 确实对原始帧做 JSON 哈希；本次在 ADR-014 和 TEST-028 中先明确语义证据，再将谱聚类的图、谱、嵌入成对内积及成员集合规范化，检查未知帧字段，并递增到 `contrast-check-v2`。非谱聚类的摘要规则未变，版本升级仅用于避免把新旧摘要直接比较。

合成回归对 MC-09/10 的重复特征子空间施加正交旋转和特征值尾数扰动，四个案例的完整核验结果与原运行一致；簇编号置换不改变摘要，篡改图边、嵌入几何或成员关系则改变摘要。定向 7 项通过。API 全量 121 项通过、覆盖率 92.22%（核验器 97%）；Ruff、文档编号和 `git diff --check` 通过。运行使用 TASK-031 的 Windows Python 3.13 隔离环境；测试输出仍有现有 SQLite 连接 `ResourceWarning` 和 Starlette 弃用提示，未作为本次谱摘要阻断项。Linux CI 和独立评审仍待 PR 更新后确认。

此修复只证明上述固定合成案例在受控正交旋转下的语义摘要稳定。跨操作系统的任意 BLAS 实现、在 `k` 处截断重复特征空间的未来案例、教学审核及学生浏览器路径仍未由这组测试证明。

合入最新 `origin/main` `34b1d9d` 时，唯一冲突在 TEST_PLAN 同一段落：保留了本任务的 TEST-028 补充检查与主线新增的 PostgreSQL CI/TEST-021 边界说明。合并后 API 全量 135 项通过、3 项 PostgreSQL 测试因本地无服务跳过，覆盖率 92.50%；Ruff、文档编号和暂存差异检查通过。临时 PostgreSQL、Web 和浏览器组合由 PR CI 继续验证。

针对跨环境验收，六个 MC-09/10 谱聚类案例侧又加入固定帧摘要金值断言。金值在 Windows Python 3.13、NumPy 2.3.5 的锁定依赖环境生成；本地 API 136 项通过、3 项 PostgreSQL 跳过、覆盖率 92.50%，Ruff 和文档编号检查通过。Linux CI 将运行同一断言；这一断言只覆盖当前锁定依赖和六个固定案例侧，不代表未来任意图形或 BLAS 版本均一致。

## 2026-10-06：跨系统金值与新增依赖审计阻断

提交 `347da75` 的 [CI 运行 37442519672](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37442519672) 中，Linux `api` 作业通过包含六侧谱摘要金值的全量测试，说明 Windows 与该 Linux 锁定依赖环境的固定案例摘要一致；`web` 在 `pnpm audit --audit-level high` 停止。失败项为 [GHSA-68fv-2mgg-jv7q](https://github.com/advisories/GHSA-68fv-2mgg-jv7q)：锁文件 `source-map-js@1.2.1` 位于 Next/PostCSS 和 Vitest/Vite/PostCSS 依赖链，修复版为 1.2.2。两条 PostCSS 版本均声明 `^1.2.1`，允许最小补丁更新。

使用项目锁定的 pnpm 11.13.1 连续执行 `pnpm audit --fix=update` 后，两条 PostCSS 路径都只升至 `source-map-js@1.2.2`，旧版从锁文件移除；`minimumReleaseAgeExclude` 仅增加该修复版本。审查未发现其他依赖改动。随后冻结安装与高危审计通过、无已知告警；Web lint、类型检查和 30 项测试通过。本地 Windows 构建在访问沙箱外的 `AppData/Roaming/nextjs-nodejs/Config` 时返回 `EPERM`，因此构建以 Linux CI 为准。提交 `2f93f52` 的 [CI 运行 37443596424](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37443596424) 七项全部通过，包含 Linux 生产构建与高危依赖审计。

## 2026-10-06：五项自动评审修复与 CI 复核

新增评审指出：手动中心目录可被就地修改；谱聚类嵌套行的未知字段被摘要忽略；其余五算法直接哈希原始浮点数；MC-09 的相似图边集仅检查既有边值；跨算法案例未校验共享 `k`。本轮先在 ADR-014 和 TEST-028 补充规则，再修正目录和核验器。手动中心改为元组；谱图边、嵌入向量、分区标签行使用精确字段集合；所有算法帧的有限浮点证据按小数点后 10 位规范化，摘要版本升至 `contrast-check-v3`；MC-09 从输入点和确定性同距顺序独立重算 kNN 边集；跨算法比较两侧都具备 `k` 时要求相等。程序断言仍使用原始数值，教学状态仍为 `pending_review`。

Windows 隔离环境完成组合回归：API 141 项通过、3 项 PostgreSQL 集成测试因本地无服务跳过，覆盖率 92.59%；Ruff、文档编号及差异检查通过。新增缺边/多边、不等 `k`、未知嵌套字段、目录不可变、非谱算法浮点尾差与全 24 例六算法摘要金值断言。提交 `7e635ed` 的 [CI 运行 37445404801](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37445404801) 中，Linux API 也为 141 项通过、3 项跳过、覆盖率 92.59%，全目录金值通过；`docs`、`api`、`postgres`、`web`、`e2e`、`e2e-postgres`、`secret-scan` 七项全部成功。此结果不代替教师逐例内容审核、非作者数学复核或学生路径 E2E。

随后评审指出，跨算法案例虽然核验了两侧共享 `k` 相等，完整审核清单却没有列出 `k`。已在 ADR-014 和 TEST-028 明确控制变量清单契约：MC-06/10 两侧都具备 `k` 时，导出的 `control_variables` 必须包含 `k`；不存在共享 `k` 的 MC-02 不增加该字段。本地 API 全量 141 项通过、3 项 PostgreSQL 跳过、覆盖率 92.59%，Ruff、文档编号和差异检查通过。最终提交的 Linux CI 以 [PR #16 检查页](https://github.com/Vantalens/Clustering-Smart-Learning/pull/16/checks) 为准，合并与教育验收仍受独立门禁约束。
