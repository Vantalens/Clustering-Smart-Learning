# GAP-002：Tutor 精确绑定当前可见帧

状态：实现、本地定向验证和自审完成，待用户确认后再进入 GAP-003。
基线：`main` `4af31b24195892960dfbb162db253a2f413ee3ef`。
源分支：`agent/tutor-gap-001-007`；目标分支：`main`；关联需求：REQ-006、FLOW-004、API-020、TEST-010；任务：TASK-GAP-002。

## 范围与验收

本阶段只修复 Tutor 提问帧漂移：工作台把时间轴当前可见帧作为提问上下文，后端精确校验并冻结该帧。不处理知识节点算法映射（GAP-003）和教学动作的实验/帧身份扩展（GAP-007）。

- TEST-GAP-002-A：API-020 必须包含 `experimentId`、`experimentVersion` 和 `frameId`。
- TEST-GAP-002-B：时间轴查看旧帧时，即使实验已有更新版本，Turn 仍冻结所选历史帧。
- TEST-GAP-002-C：帧 ID 与实验或版本不匹配时返回 409，且不创建 Turn。
- TEST-GAP-002-D：K-Means 与其余五种算法都上报当前时间轴帧；草稿或无确认帧时禁止发送。
- TEST-GAP-002-E：网络重试沿用第一次请求冻结的帧和幂等键，不因时间轴后来变化而漂移。

## 根因与修复

工作台本身已经持有准确的 `frameIndex` 和 `frameId`，但 TutorPanel 提问时重新读取学习会话的最新实验 ID/版本；TutorService 又在该版本内选择最后一帧。因此画面停在历史帧时，提问与回答锚点不一致。

前端新增 `TutorFrameContext`，由当前算法工作台把所见实验、版本和帧逐层交给 TutorPanel。创建 Turn 时将该上下文与问题、幂等键一起冻结到会话存储；草稿没有服务端确认帧，因此发送按钮禁用并显示原因。

API-020 的 HTTP 请求模型现在强制要求 `frameId`。服务端在本人学习会话内按指定实验、版本和帧主键精确查询；不存在或错配时返回 `EXPERIMENT_FRAME_CONFLICT`。历史帧是不可变记录，所以请求版本低于实验当前版本时仍可用于解释；高于当前版本则继续返回版本冲突。

## 影响面与审核

`rg` 检查了 `CreateTurnRequest`、API-020、TutorPanel、两个工作台、`frameIndex`、`frameId`、重生成和教学动作链路。数据库已有 `tutor_turns.frame_id`，本阶段不需要迁移。停止、续传和重新生成继续沿用原 Turn 的冻结帧。

自审覆盖正确性、所有权、隐私、模型输入、幂等、状态切换、可维护性和用户提示。帧上下文仅包含资源 ID，不新增个人信息；算法事实仍由服务端快照提供。历史帧生成教学动作时，既有版本保护会取消已经过期的动作，不会修改当前实验。

非阻断问题 `[P2][test][tutor]`：为保持既有直接服务层测试调用兼容，内部 `CreateTurnRequest` 暂时允许不传 `frame_id` 并退回该版本最后一帧；公开 HTTP 模型 `CreateTurnApiRequest` 强制必填，生产路由无法走兼容分支。后续可在迁移全部内部调用后删除该分支。

## 本地验证

- Tutor Pytest：**51 passed**；新增必填契约、历史帧冻结和错配拒绝用例。
- TutorService 覆盖率：**90%**。
- Web 定向 Vitest：`tutor.test.ts` **4 passed**。
- Web TypeScript：通过。
- Web ESLint：变更文件通过。
- Next.js 生产构建：通过，7 个路由完成构建。
- Ruff 与 `git diff --check`：通过。

本机 FastAPI TestClient 用例存在既有的无输出长时间等待，因此 HTTP 集成用例未在本地形成通过证据；请求样例已补充 `frameId`，仍需 CI 复核。Web 全量 Vitest 在当前 Windows 沙箱中因临时 SSR 文件 `ENOENT` 失败，定向测试通过且生产构建通过。未运行真实 PostgreSQL 和浏览器时间轴 E2E，这两项保留为 PR/CI 门禁。

## RACI 与 Git

- Responsible / Executor：Codex。
- Accountable：项目 Owner。
- Consulted / Informed：刘可欣及团队维护者。
- 阶段角色：实现与自审完成，等待用户验收。
- Git：尚未提交、推送或创建 PR；GAP-001 与 GAP-002 当前都只存在于本地工作树。
