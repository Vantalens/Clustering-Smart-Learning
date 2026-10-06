# 聚类智学：当前进度、任务拆分与下一轮开发

核对时间：2026-10-05（北京时间）
事实基线：远端 `main` 为 `34b1d9d4b6fa193d04b6cd0e4e9a92c8ccbbefbd`；PR #13、#17、#18、#19、#20 已合并；PR #14、#15（本报告）、#16 仍开放
范围：15 项需求；目标仍是使用 Stub 和合成数据的本地发布候选，不包含正式上线或真实学习者研究

## 1. GitHub 与验证状态

| 交付 | 已核对的证据 | 当前结论 |
|---|---|---|
| 集成基线 | [PR #13](https://github.com/Vantalens/Clustering-Smart-Learning/pull/13) 已于 2026-10-04 合并，提交 `1461a49`；PR 的 `api`、`web`、`docs`、`secret-scan` 四项 CI 成功 | 账号、事务持久化、六算法、Web 工作台、Tutor Stub、主动观察和合成研究能力已进入 `main`；宽范围变更仍缺非作者分模块复核 |
| Tutor Harness | [PR #14](https://github.com/Vantalens/Clustering-Smart-Learning/pull/14)，提交 `045d59d`；[CI 运行 37205685331](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37205685331) 四项均成功 | PR 开放、未合并；50 条合成样例自动检查 45 条通过，5 条连续追问失败。REQ-006 是 P0；这 5 条必须通过，或由 Owner 对具体缺口作明确书面豁免，记录失败后续处理不能替代放行门槛。另有拒答引用无关帧事实的未解决 P2 评审；人工教学量表未做 |
| 学习证据与复习 | [PR #20](https://github.com/Vantalens/Clustering-Smart-Learning/pull/20) 于 2026-10-05 合入 `main`，合并提交 `0e0d0d3`；最终 [CI 运行 37311951506](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37311951506) 五项全绿，PostgreSQL 集成 9 passed；失效投影保留剩余有效证据 ID | 已进入 `main`；课程/评分来源审核、教师评估、带数据恢复和完整浏览器教学路径仍需完成 |
| 误概念对照 | [PR #16](https://github.com/Vantalens/Clustering-Smart-Learning/pull/16)，提交 `1bbe968`；24 个合成案例覆盖 MC-01～12；[CI 运行 37206275296](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37206275296) 四项成功 | PR 开放、未合并；未解决 P2 指出重复特征值下原始特征向量可能随 OS/BLAS 变化，因而 frame digest 不可跨环境复现；须修复并做跨实现验证。全部案例继续标为 `pending_review`，教师审核、正式双侧快照和学生路径未完成；ADR 编号已改为 ADR-014 |
| PostgreSQL 临时库集成 | [PR #17](https://github.com/Vantalens/Clustering-Smart-Learning/pull/17) 于 2026-10-05 合入 `main`，合并提交 `bc67f9e`；最终 [CI 运行 37311463005](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37311463005) 的 `api`、`web`、`docs`、`secret-scan`、`postgres` 五项全绿，PostgreSQL 集成 9 passed；含 DSN 路由保护修复 | 已进入 `main`；带数据恢复、RTO/RPO、候选环境与独立安全审核仍未验收 |
| 浏览器 E2E 基线 | [PR #18](https://github.com/Vantalens/Clustering-Smart-Learning/pull/18) 于 2026-10-05 合入 `main`，合并提交 `34b1d9d`；[CI 运行 37317011825](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37317011825) 七项全绿：内存 Edge 7 passed/1 skipped，PostgreSQL 浏览器 1 passed；新增 Windows 进程树关闭与启动参数保护 | 已进入 `main`；页面隐藏时长和 Observer 规则仍跳过；候选 HTTPS/同源代理、真实跨设备网络、备份恢复、其他浏览器与 P95 仍须独立验收 |
| 层次聚类 500 点性能 | [PR #19](https://github.com/Vantalens/Clustering-Smart-Learning/pull/19) 已于 2026-10-05 由 Owner 合并到 `main` 提交 `f385b68`；[main CI 运行 37281622064](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/37281622064) 成功；500 点三种连接准则各 501 帧完全一致 | 已进入 `main`；本机少量交替预热样本初始化中位数 0.671→0.472 秒，不能替代候选环境 P95。PR 无完成的非作者算法复核记录，仍须补独立审查 |
| Tutor 冻结追问上下文 | `agent/task-026-tutor-followup` 已暂存 7 文件，API 116 项通过、覆盖率 92%；无公开接口与数据库模式变化 | 关键代码提交确认尚未收到；无提交、PR 或 CI。当前只定位历史主题与版本/帧，不宣称 PR #14 的 5 条追问失败已解决 |

上表中的测试数来自各自工作树或 CI 作业，不能相加为统一通过数。`main` 的需求追踪矩阵按完整验收计为 **0 项 done、13 项 in_progress、2 项 todo**；已合入实现与测试证据不自动将完整需求标为 done。当前没有开放的 GitHub Issue；开放 PR 为 #14、#15（本报告）和 #16。

## 2. 十五项需求的实际进度

| 需求 | `main` 状态 | 当前能力与下一项可验收工作 |
|---|---|---|
| REQ-001 账号 | in_progress | Cookie/CSRF、会话轮换、所有权和 PR #17 PostgreSQL 集成已进入 `main`；最终 PG 作业 9 passed。限流、候选 HTTPS 和独立安全检查仍缺。 |
| REQ-002 学习首页 | in_progress | PR #20 的学习地图、合成掌握投影和复习入口已进入 `main`；规则、课程/评分来源与教学效果审核仍待完成。 |
| REQ-003 K-Means 工作台 | in_progress | PR #18 已在 `main`；内存 Edge 7 passed/1 skipped、PostgreSQL 持久化浏览器 1 passed，dev 进程树测试 6 passed。页面隐藏时长、候选视觉和真实多设备仍待验收。 |
| REQ-004 六算法 | in_progress | 三类逐步帧、三类关键阶段帧与专用指标已进入 `main`；PR #19 的层次聚类优化已合并且 main CI 成功，500 点输出一致，仍待候选 P95、PG 回放和非作者算法事实复核。模糊 C-Means 性能差异已准备，关键提交确认及独立 PR/CI 尚未完成。 |
| REQ-005 历史与事件 | in_progress | PR #17/#18 数据库与浏览器证据已进入 `main`；离线语义事件补传、重复回放去重及隔离上下文恢复有 CI 覆盖；页面隐藏时长、候选网络和 API-012 仍未完成。 |
| REQ-006 Tutor | in_progress | 冻结帧、审核状态过滤、Stub、SSE 与动作卡已有；PR #14 五条连续追问 P0 失败未解决，不得以记录失败代替合并门槛；拒答事实绑定另有 P2 未解决。TASK-026 有界历史与版本隔离已暂存，尚待关键提交确认；千帆保持关闭。 |
| REQ-007 受控动作 | in_progress | 白名单、确认和版本冲突已有；补真实浏览器确认/拒绝/过期路径及独立权限检查。 |
| REQ-008 主动观察 | in_progress | 默认关闭、语义事件、Worker、勿扰与频率门控已有；补 PG 调度、浏览器 SSE 和打扰量表。 |
| REQ-009 掌握与复习 | in_progress | PR #20 已进入 `main`，提供学习证据规则和复习投影；课程节点/评分来源审核、教师确认和完整学习效果评估待完成。 |
| REQ-010 挑战 | todo | 预测→运行→解释→迁移及无辅助测评尚无完整路径；依赖已审核案例与学习证据接口。 |
| REQ-011 研究治理 | in_progress | 默认关闭授权、撤回、删除请求登记和 `.invalid` 合成导出已有；保存期限、审批、删除执行与双人复核待定。 |
| REQ-012 质量恢复 | in_progress | PR #17 PostgreSQL CI、PR #18 双模式浏览器 CI、PR #19 500 点优化均已进入 `main`；完整 E2E、候选 P95、故障注入、带数据备份恢复、独立安全评审和 TEST-022 未完成。 |
| REQ-013 申报证据 | todo | 2027 正式通知、容量和导师支持证据未核实；不得以计划文档替代来源。 |
| REQ-014 诊断对照 | in_progress | 六算法事实帧已在 `main`；PR #16 的 24 合成案例未合并，跨 OS/BLAS digest 复现问题与教师审核仍阻断。 |
| REQ-015 创新测评 | in_progress | 六算法能力与阶段视图已有；无辅助测评、评分量表、消融条件和研究验收待做。 |

## 3. 下一轮短期任务包与建议责任

执行者可按可用时间调整；下表指定的是交付责任和独立复核边界。每包使用新的短期 `agent/*` 分支、独立 PR、契约及测试同步、Owner 在 CI 与评审后合并。作者不能代替教师或非作者签署。

| 优先级 | 任务包与依赖 | REQ / TASK / TEST | 建议执行 / 复核 | PR 完成条件 |
|---|---|---|---|---|
| P0 | **收口 PR #14：Tutor 合成 Harness** | REQ-006 / TASK-021～026 / TEST-010～012 | 李子正或可用开发者；刘可欣审教育边界，尧望审权限，卢欣悦记录结果 | 修复拒答误绑定帧事实的 P2；五条连续追问用例全部通过，或由 Owner 对具体残余问题作书面豁免后再合并。仅记录失败或把失败移到后续任务不满足门槛。人工教学量表另验。 |
| P0 | **收口 PR #20：学习证据与复习** | REQ-002/009 / TASK-020/031 / TEST-003/016 | 李子正或可用开发者；刘可欣审规则，尧望审数据库，卢欣悦验收 | 已合入 `main`（`0e0d0d3`），最终 CI 五项通过且 PostgreSQL 9 passed；课程/评分来源和教学规则审核、带数据恢复仍单独验收。 |
| P0 | **收口 PR #16：24 个固定对照案例** | REQ-014/015 / TASK-042～046 / TEST-025～029/031 | 刘可欣或可用开发者；李子正审程序真值，指导教师审内容 | 先修复并跨 OS/BLAS 验证 spectral frame digest 稳定性；保留 24 例 `pending_review`，非作者核验控制变量，教师逐例审核后再合并；再规划双侧持久化和回放。 |
| P0 | **收口 PR #17：PostgreSQL 临时库 CI** | REQ-001/005/012 / TASK-038 / TEST-006/007/021 | 李子正或可用开发者；尧望审数据库边界，卢欣悦验收 | 已合入 `main`（`bc67f9e`）；DSN 路由覆盖修复随最终分支合入，最终 CI 五项通过、PG 集成 9 passed。TEST-021 带数据备份恢复和 RTO/RPO 继续单独验收。 |
| P0 | **收口 PR #18：浏览器 E2E 基线** | REQ-003/005/012 / TASK-018/037/038 / TEST-005/006/008/023 | 胡育诚或可用前端开发者；刘可欣审帧语义，卢欣悦复现 | 已合入 `main`（`34b1d9d`）；CI 七项全绿，内存 Edge 7 passed/1 skipped、PostgreSQL 浏览器 1 passed、进程树单测 6 passed。页面隐藏规则、候选跨设备与 HTTPS 仍另行验收。 |
| P0 | **补 PR #19 合并后算法复核与性能证据** | REQ-004/012 / TASK-038 / TEST-006/027 | 李子正或可用算法开发者；另一算法成员复核，卢欣悦记性能证据 | `main` CI 已绿且 500 点完整帧一致；非作者复核堆清理与同距顺序，候选环境采集多轮 P95 后再判定。Owner 已合并不代替独立签署。 |
| P1 | **Tutor 连续追问与策略升级**，依赖 PR #14 | REQ-006 / TASK-026 / TEST-010～012 | 李子正或可用开发者；刘可欣审教学，尧望审权限 | TASK-026 的有界历史与跨版本隔离待具体提交确认、PR/CI；PR #14 的五条 P0 失败须先按上项关闭，后续再做 L1→L3 和人工量表。 |
| P1 | **挑战与无辅助测评**，依赖已审核案例和 TASK-031 | REQ-009/010/015 / TASK-031/033/034/047 / TEST-016/017/030 | 胡育诚、刘可欣或可用开发者；卢欣悦验收、指导教师审量表 | 预测、运行、解释、迁移的不可变证据；正式测评关闭 Tutor，完成 TEST-017/030 与浏览器验收。 |
| P1 | **候选环境与核心 E2E** | REQ-012 / TASK-037～040 / TEST-020～023 | 尧望协调前后端与数据库；卢欣悦主验 | 在独立候选环境复核 PostgreSQL 0001～0005、带数据备份恢复和并发幂等；两浏览器恢复、断网补传、500 点 P95 和故障注入。PR #17 空库 CI 不替代这些验收。 |
| P1 | **模糊 C-Means 500 点性能** | REQ-004/012 / TASK-038/045 / TEST-028（性能门禁归 TASK-038） | 李子正或可用算法开发者；另一算法成员复核 | 已备好的 3 文件差异在明确确认后提交独立 PR；维持零距离语义与固定输入完整帧一致，CI、非作者事实复核及候选 P95 分别记录。 |
| P0 | **研究数据治理** | REQ-011 / TASK-035/036 / TEST-018/019 | 卢欣悦协调；李子正审数据、尧望审审批 | 依照 REQ-011 的 P0 优先级完成授权/撤回、白名单匿名导出和双人审批；保存期限与适用审批确定前真实导出保持关闭。 |
| P1 | **2027 申报来源与测评证据** | REQ-013/015 / TASK-041/047/048 / TEST-024/030/031 | 卢欣悦协调；尧望和指导教师复核 | 归档正式通知、容量和导师支持来源；在来源核验前明确标注待确认项，不把未知日期或权重写成门槛；测评量表另行审核。 |
| 最后 | **RC 门禁和独立验收**，依赖上述能力及环境 | 全部 REQ / TASK-038～040/048 / TEST-020～023/031 | 卢欣悦主验、尧望集成、模块非作者及指导教师签署 | 31 项计划测试、核心 E2E、50 条 Harness 自动/人工结果、REV-001/002、TEST-022、安全隐私和回滚证据齐备后，才固定 `main` SHA 并考虑 RC Tag。 |

推荐执行顺序：PR #17、#20、#18 已按依赖和 CI 顺序合并，PR #15 本次同步 canonical 进度与稳定任务映射后完成文档收尾。下一步先处理 PR #14 的五条连续追问 P0 失败和拒答事实绑定 P2，再修复 PR #16 的跨 OS/BLAS digest 并完成教师审核；未满足各自门禁前保持开放。之后推进候选环境、独立复核与剩余 TASK；PR #20 的学习规则审核、PR #16 的教师审核、PR #14 的 P0 Harness 通过各有独立验收边界。

## 4. 当前阻断与发布判断

- PR #17 已合入 `main`（`bc67f9e`）；最终 CI 运行 37311463005 的 PostgreSQL 作业 9 passed。带数据备份恢复、RTO/RPO、候选环境和独立安全审核仍未验证。
- PR #20 已合入 `main`（`0e0d0d3`）；最终 CI 运行 37311951506 五项全绿，PostgreSQL 集成 9 passed。真实课程/评分来源审核、带数据恢复和完整教学效果仍缺。
- PR #18 已合入 `main`（`34b1d9d`）；CI 运行 37317011825 七项全绿，内存 Edge 7 passed/1 skipped，PostgreSQL 浏览器 1 passed。页面隐藏时长仍跳过；候选 HTTPS、带数据恢复、真实跨设备和 P95 不由该 CI 代签。
- PR #19 的 500 点输出一致与本机性能提升已进入 `main`，主线 CI 成功；独立候选 P95 和非作者算法复核未完成。FCM 优化尚未提交。
- PR #13 范围广，尚未留下完整非作者分模块复核记录；移除 Next 专用 lint 预设后的规则覆盖仍需独立审计。
- PR #14 的 45/50 是程序可观察条件的基线；五条连续追问 P0 用例失败，拒答还会引用无关帧事实。五条用例全部通过或获得具体、书面 Owner 豁免，并修复 P2 前不得合并；教学量表没有人工评分。
- PR #16 的 24 个对照案例通过 CI，但重复特征值会导致跨 OS/BLAS 谱 frame digest 不稳定；修复并跨环境验证前不合并。教师审核和双侧持久化回放仍缺。
- PR #15 正在补 canonical `progress.md`、需求追踪矩阵与稳定任务映射；REQ-011 研究数据治理保持 P0，REQ-013 申报证据保持 P1，不应混成 P2 任务包。REV-001/002、TEST-022 和发布验收不能由开发者自验代签。

**结论：当前是功能开发与评审阶段，不满足本地发布候选或 RC Tag 门禁；正式上线与真实学习者研究仍不在本轮终点。**
