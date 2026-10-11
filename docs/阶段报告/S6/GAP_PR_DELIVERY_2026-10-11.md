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
| `f19e2a5` | 八个逐项确认的历史扫描误报指纹 |
| `fa45879` | 当前 PR、首次固定提交 CI 与独立审核边界 |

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

[第二次 CI 38074503069](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/38074503069)对应 head `fa4587922777f088e42fa7446149805568320460`，八项全部通过。后续发现仓库默认 squash 会改变历史指纹，补充 `.gitleaks.toml` 继承全部默认规则，仅在 generic-api-key 下要求“指定文件 AND 八个已核实值之一”，按 [Gitleaks 官方配置](https://github.com/gitleaks/gitleaks#configuration)保留内容规则的提交无关性。未豁免整份文件、通用 SHA-256 模式或扫描规则。

使用项目忽略目录中的官方 Gitleaks 8.30.1，经发布方 SHA-256 校验后验证，不修改系统 PATH：禁用历史忽略指纹的 PR 全历史扫描为 0 命中；模拟合并后文件扫描为 0 命中；同一 manifest 中的新值、同一 smoke 脚本中的新密码、其他文件中的相同假密码分别产生 1 个命中并返回失败。检查只输出计数，不输出匹配值。该补充配置的最新 CI 状态继续以 PR Checks 为准。

[CI 38076083355](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/38076083355)对应 head `0bed8ccb216f45afc084d473ef8d2f6ede7f854b`，八项全部通过，包含下表 R1～R5 修复。之后新增 R6～R8 自动评审问题并逐项修复，最终固定提交检查以 PR Checks 为准，不能用这个较早运行代替后续提交的 CI。

[CI 38077006077](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/38077006077)对应 head `948efbc9eb786acceaec6b6eed11e3919f2c60d9`，八项全部通过，包含 R1～R8。API/Worker 295 passed、8 skipped，覆盖率 92.39%；PostgreSQL E2E 通过，包含丢失测评恢复、旧帧零确认请求和返回原帧后成功确认。随后补充 R9 内容审计修复，其固定提交验证仍以 PR Checks 为准。

[CI 38109353914](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/38109353914)对应 head `435fe159a52aa321ce27718d7e13ea6afb091d80`，八项全部通过，包含 R1～R9。随后补充 R10～R12 与本机端口恢复，后续固定提交结果继续以 PR Checks 为准。

[CI 38110307217](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/38110307217)对应 head `36dca8c171bf6e89b67a546c675abda41127e8ff`，八项全部通过；API 301 passed、9 skipped、覆盖率 92.41%，PostgreSQL 15 passed，PostgreSQL 浏览器 3 passed。R1～R12 自动评审线程已依据该结果关闭。后续 R13～R15 继续单独修复和验证，未把较早 CI 代替新提交结果。

## 审核和证据边界

PR 自动代码评审返回以下问题，修复范围限于现有用户路径和一致性；实施前冻结为本 PR 阻断项。代码修复和本地回归已完成，最新 CI 与线程状态以 PR Checks 和实际评审线程为准。

| 跟踪项 | 严重级别/类型/模块/阶段 | 修复与验收范围 | 提交 |
|---|---|---|---|
| PR34-R1 | P1 / security / content-challenge / review | 访问目录、创建、运行和提交时核对被审核案例摘要与核验器版本；变更案例不能借旧批准版本执行或评分 | `0f2779a`；案例、核验器、缺失案例三类回归通过 |
| PR34-R2 | P1 / ux / challenge / review | API-038 返回本人未完成测评的最小标识；目录可继续或放弃，响应丢失/刷新后仍能恢复，其他账号不得获取该标识 | `cbb6c94`；跨账号/内容撤回回归通过，E2E 模拟保存后丢失响应 |
| PR34-R3 | P1 / bug / candidate-web / review | 镜像构建时冻结 API_PROXY_TARGET，运行环境不能改写已生成路由；实际构建并从 Web 服务内部验证代理 | `6918c76`；重建镜像，直接通过 Web 读取六算法目录成功 |
| PR34-R4 | P2 / robustness / tutor-budget / review | 用量结算与认领胜负判断使用同一账号/回合锁和事务，停止/测评并发不能留下 completed 的错账 | `63f0ab6`；最终认领锁前停止的确定性竞态回归通过 |
| PR34-R5 | P2 / bug / learning-review / review | 保留已取消复习任务的生命周期；新提交只可能完成先前 pending 项，旧 cancelled 不改写为 completed | `ec0c35d`；练习、测评、再次测评后的旧取消历史回归通过 |
| PR34-R6 | P1 / security / observer-assessment / review | 测评入口取消账号所有待处理/已送达主动提示；生成、读取和响应使用同一账号测评锁，覆盖另一实验页和恢复旧候选 | `eb01a26`；pending/delivered 两类跨会话回归及测评结束后恢复通过 |
| PR34-R7 | P2 / robustness / tutor-actions / review | 可见帧、实验或草稿不匹配时，在确认 HTTP 请求之前拒绝；建议保持 pending，可回原帧再确认 | `c3d9487`；浏览器回归检查旧帧零确认请求、返回原帧成功确认，结果以固定 PR CI 为准 |
| PR34-R8 | P2 / security / synthetic-deletion / review | 删除同事务清理 compute/tutor/tutor-stream 的账号桶，保留其他账号和匿名桶；限流写入持有账号锁，迟到请求不能重建已删除账号的桶 | `080cef7`；删除计数、保留行、重试和三类迟到写入回归通过 |
| PR34-R9 | P2 / security / content-audit / review | 正式审核包与 synthetic-fixture 标志组合在写入前拒绝；导入审计原因取自实际内容状态，不能把正式学生可见内容记为合成演练 | `435fe15`；矛盾组合不产生 release/snippet/audit 行，正常批准导入和幂等重试保留正确审计，本地回归通过 |
| PR34-R10 | P1 / bug / content-release / review | 重新审核复用内容相同的片段，ID/版本碰撞但内容不同则回滚；导入/撤回按一致锁顺序处理，共用片段仅在最后批准引用撤回时退休 | `8c83f58`；旧版本先撤回/后撤回两类本地回归通过，新增 PostgreSQL 实库用例由 CI 执行 |
| PR34-R11 | P1 / educational / learning-evidence / review | 本人已有同案例尝试时，无辅助答题记 practice；只有本人未尝试的案例可记 transfer；返回 transferEligible 并说明同题复习 | `44eb84e`；练习/测评/放弃后的同题回归及新案例正向回归通过，浏览器增加同题复习路径 |
| PR34-R12 | P2 / bug / review-lifecycle / review | 先完成该节点已存在的 pending 任务，再记录证据触发投影；保留旧 cancelled，新增下一次 pending 不误完成 | `6d26062`；真实两轮投影后再测评与答案重放回归通过 |
| PR34-R13 | P1 / security / candidate-evidence / review | 检查时重新获取当前 Git SHA、分支、dirty 和源码摘要；四项身份变化或读取失败均不能由旧 manifest 放行 | `5449d9e`；四字段漂移/读取失败回归通过，实际旧归档检查仍 eligible=false |
| PR34-R14 | P2 / robustness / challenge-idempotency / review | 相同指纹的已保存创建/答案先恢复，再对新操作执行可变内容校验；撤回或变更后不新建尝试、不重复记分，不接受改写 | `5eea980`；练习/测评、撤回/变更、原答案/改写六类回归通过 |
| PR34-R15 | P2 / concurrency / tutor-assessment / review | 以固定顺序锁定待取消回合后插入 completion，避免另一个 tab 的 stop 产生相同 sequence=1 | `36fe755`；独立空 PostgreSQL 的确定性 stop/assessment 竞争回归 1 passed |
| PR34-R16 | P2 / privacy / anonymous-rate-limit / review | 匿名 IP 使用随机盐的进程内计数，窗口到期清理，最多 4096，容量满时拒绝新地址并保留活跃计数；账号继续数据库共享和删除锁 | 后续限流/播放提交；两种存储模式、到期、容量压力与账号共享回归通过 |
| PR34-R17 | P2 / ux / playback-tutor-confirmation / review | 两类实验按实际播放是否推进报告忙碌，最后一帧清除播放标记，事件状态同步为 idle；自然完成后允许同帧建议确认 | 后续限流/播放提交；增加自然播放完成后 HTTP 200 确认浏览器回归，由最新 PR CI 验证 |

R4/R5 影响可审计账本和学习记录一致性，按项目规范在当前 PR 修复。上表是 PR 等价问题跟踪，不代表人工独立审核已通过。

R6 涉及测评无辅助边界，R7 涉及动作确认审计，R8 涉及删除完整性，均属于当前用户路径的阻断修复。R6/R8 的新增源码与现有账号锁顺序一致，不新增模型工具权限、迁移或真实账号删除授权。

修复后本地全量 API/Worker 为 293 passed、8 skipped，覆盖率 92.40%、Worker 97.96%；其中产品准备度回归 43 项通过。Web TypeScript、ESLint 和 32 项 Vitest 通过。重建的 HTTPS 合成候选 12 项通过，包含新增 `builtWebApiProxy`，该检查直接经过已构建 Next 路由，未把 Nginx 直接转发到 API 误当作 Web 代理证据。[本地回归说明](./evidence/PR34_2026-10-11/review-local-summary.json)、[原始 API 记录](./evidence/PR34_2026-10-11/pr34-api.txt)与[候选原始记录](./evidence/PR34_2026-10-11/pr34-candidate-https.json)保留工作树 dirty 和本地合成边界，不替代固定 PR/main CI。

R6～R8 修复后再次验证：API/Worker 295 passed、8 skipped，覆盖率 92.39%；产品准备度与 Observer 定向回归 55 passed。Web 类型、ESLint 和 32 项 Vitest 通过，新建 API/Web 镜像的 12 项 HTTPS 检查再次通过。分别保留[第二轮本地摘要](./evidence/PR34_FOLLOWUP_2026-10-11/review-followup-summary.json)、[API 原始记录](./evidence/PR34_FOLLOWUP_2026-10-11/pr34-followup-api.txt)和[HTTPS 原始记录](./evidence/PR34_FOLLOWUP_2026-10-11/pr34-followup-candidate-https.json)，旧归档不覆盖；新增浏览器回归由本 PR CI 执行。

R9 补充内容审计断言后，产品准备度 45 项全部通过，Ruff 与 diff 检查通过，[原始回归记录](./evidence/PR34_FOLLOWUP_2026-10-11/pr34-content-provenance.txt)另存。测试中的 review receipts 明确为夹具，不是教师实际签署；本轮没有真实批准包进入本地服务或候选环境。

R10～R12 与端口恢复后：API/Worker 301 passed、9 skipped，覆盖率 92.41%；产品准备度与证据工具定向回归 56 passed；Web 类型、ESLint、32 项 Vitest 通过。新增 PostgreSQL 再审核用例在本地全量中如实跳过，由固定 PR CI 的专用实库作业执行，不能把 skip 称为通过。[生命周期原始记录](./evidence/PR34_LIFECYCLE_2026-10-11/pr34-final-api.txt)和[本轮摘要](./evidence/PR34_LIFECYCLE_2026-10-11/review-lifecycle-summary.json)另存，不覆盖既有归档。

本机服务重启时，Windows 将 7998～8097 列为保留端口，8000 绑定返回错误 13；18000 可绑定。`5fbb568` 新增私有 LOCAL_API_PORT 并同步回环 Web 代理，保留合成库/Stub 约束。当前 API 就绪、学习页和 Web API 代理均返回 200，代理元数据为 postgres/stub；未修改系统保留端口配置。默认 8000 的 CI/候选部署不变。

R13～R15 完成后的本地全量为 308 passed、10 skipped，覆盖率 92.47%；新增原生 PostgreSQL 竞争场景已单独运行并通过，后续完整实库作业由 PR CI 执行。本轮检查旧证据材料返回 eligible=false、15 项阻断，未改写旧清单或签署字段。[原始 API 记录](./evidence/PR34_GATES_2026-10-11/pr34-gates-api.txt)、[实库竞争记录](./evidence/PR34_GATES_2026-10-11/pr34-stop-postgres.txt)和[本轮说明](./evidence/PR34_GATES_2026-10-11/review-gates-summary.json)另存。

代码自审覆盖所有权、来源/CSRF、可见帧/旧动作、测评锁、内容撤回、共享预算、迟到用量、删除重试及证据排除。Copilot 自动评审报告请求方额度不足，未执行代码评审；没有独立 reviewer 通过结论。真实教师、REV-001/002、研究实测、非作者复现、正式固定 main 候选和 Owner 放行继续开放。

[本地交付记录](./GAP_008_015_DELIVERY_2026-10-11.md)和 [不可覆盖归档清单](./evidence/GAP_2026-10-11/manifest.json)保留提交前分支、dirty、相关源码快照和合成证据。其 sourceTreeDigest 不能代替本 PR 提交身份；没有为 PR 改写旧归档、追认人工签署或把候选门禁标记为合格。完整 REQ 验收仍为 0 done，本 PR 未创建候选 Tag、合并或生产发布。


## 同步已发布主线与迁移链

Owner 在本 PR 评审期间将 PR #33 合入 main `729fc7fe22ded129641c9615db93bca9a3094e71`。本 PR 同步该主线，保留 GAP-001～007 的可见帧、六算法节点、学习试点、会话恢复、线程池与动作身份检查；十五项 PR 修复也保持生效。PR #33 已发布的 API-038～040 保持原含义，本 PR 双侧挑战现映射 API-044～049，HTTP 路径不变，历史编号和归档不重写。

主线 `20261010_0007_learning_assessment_attempts.py` 与发布文件逐字相同。本 PR 八张新增表改为接续的 `20261011_0008_product_readiness.py`，API 与 Worker 采用同一当前版本常量。兼容入口仅接受显式 local 且八张表全部符合冻结列定义的旧任务草稿；缺表、列定义不同和非 local 均拒绝，主线学习表缺失时仅添加该表。本任务旧本地合成库已备份并验证升级：原有 31 张表的行数和数据摘要全部相同，新学习评估表为空。备份、连接信息和原始行数据均留在 Git 忽略目录，未纳入提交；未操作真实已有用户库或生产库。

合入后全量 API/Worker 为 336 passed、10 skipped，覆盖率 92.44%；独立空 PostgreSQL 专项 16 passed、无跳过，实际验证升降级、账本和 stop/assessment 竞态；Web 类型、ESLint 和 41 项 Vitest 通过。历史帧还补充两类配置快照回归：后续元数据改变仍使用对应历史配置/点集，历史快照缺失则拒绝且不创建回合。浏览器、依赖审计和恢复作业继续由最新 PR CI 执行，较早提交的全绿不替代此次检查。

[主线同步摘要](./evidence/PR34_MAIN_SYNC_2026-10-11/main-sync-summary.json)、[API 原始记录](./evidence/PR34_MAIN_SYNC_2026-10-11/pr34-integrated-api.txt)、[PostgreSQL 原始记录](./evidence/PR34_MAIN_SYNC_2026-10-11/pr34-integrated-postgres.txt)与[Web 原始记录](./evidence/PR34_MAIN_SYNC_2026-10-11/pr34-integrated-web.txt)另存，明确保留测试时父提交与 dirty 边界。真实教师审核、独立签署、非作者复现和正式候选门禁继续开放。

## 后续匿名限流与播放确认回归

R16/R17 修复后，全量 API/Worker 为 339 passed、10 skipped，覆盖率 92.62%；Web 类型、ESLint 和 41 项 Vitest 通过。匿名计数在进程内按窗口到期，使用每实例随机盐，容量满时不驱逐仍有效的计数；已登录账号继续跨实例数据库限流并持有删除一致性锁。进程重启会重置匿名计数，该路径不代表集群入口总量控制，真实部署入口限流仍须独立验证。

原有 README、首页和 Next 自动生成文件已从专用 stash 恢复，并在启动前后核对三份 SHA-256 全部相同；未丢弃该 stash 或私有备份。重启后的学习页和 Web API 代理返回 200，完整 HTTP 注册→学习会话→初始化→明确可见帧提问→SSE text_delta/completed 通过，元数据为 postgres/stub，未调用真实模型。受既有浏览器工具安全限制，本轮未执行本机手动 UI 操作，浏览器交互由最新独立 CI 验证。

[本轮摘要](./evidence/PR34_INGRESS_PLAYBACK_2026-10-11/ingress-playback-summary.json)、[API 记录](./evidence/PR34_INGRESS_PLAYBACK_2026-10-11/pr34-ingress-playback-api.txt)与[本机 Tutor 链路](./evidence/PR34_INGRESS_PLAYBACK_2026-10-11/pr34-integrated-local-tutor-smoke.json)另存。最新固定提交的 CI 和线程状态以 [PR Checks](https://github.com/Vantalens/Clustering-Smart-Learning/pull/34/checks) 为准，未覆盖或改写以前的归档。

[CI 38115011591](https://github.com/Vantalens/Clustering-Smart-Learning/actions/runs/38115011591)对应 head `340f64eeca6e3728c98f7c1cdc67ac6221f8b0a7`：docs、api、postgres、recovery、web、e2e、secret-scan 七项通过；PostgreSQL 浏览器中的自然播放确认已通过，完整教学场景因合并后的第六次注册触发每分钟 5 次入口限制而停在注册页。本轮将教学测试改为遵守响应中的 Retry-After 后再提交一次，保持产品限制不变，后续固定提交重新执行全部 CI；不能把本次运行称为八项通过。

另外从固定 `340f64e` 的 git archive 构建 API/Web 镜像，不包含原有未提交首页或私有配置；用新建的专用候选卷和独立子网完成 [12 项 HTTPS 检查](./evidence/PR34_INGRESS_PLAYBACK_2026-10-11/candidate-https-340f64e.json)，包含实际构建的 Web API 代理、来源/CSRF、SSE、未审核内容关闭、入口 429 和数据库故障/恢复告警。验证后只停止该次编排，旧卷和本机 Tutor 服务继续保留；rcEligible=false。后续 Retry-After 补丁只改测试和证据说明，API/Web 镜像对应源码保持上述固定版本。
