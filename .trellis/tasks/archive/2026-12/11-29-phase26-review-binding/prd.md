# 第 26 期：审核 ETag 与账号绑定接线（#39 前端半场）

## 背景

台账第 7–9 期已在 `POST /api/review/submit/{thread_id}` 接上 `expected_account_id` /
`expected_review_etag` 双侧护栏，`GET /api/review/pending/{thread_id}` 也已经返回
`review_etag` 与 `account_id`。但 `frontend/src` 里对这两个字段**零引用**，UI 从不回传，
所以这道"防跨号错发 / 防双端踩踏"的护栏在生产里永远不会触发——和上一期 TRACER 契约
同一种病：护栏存在，但打不到。

同时发现护栏本身有一处语义缺陷：绑定断言比较的是**发布目标账号**
（`publish_options.account_id or values.account_id`），而审核页的发布账号选择器允许运营者
显式改选另一个账号发布。若 UI 按"这条审核属于哪个账号"回传，跨账号发布会误报 409，
护栏反而变成功能阻碍。

## 目标

1. 后端：把"账号绑定"断言收敛到**工作流自身所属账号**（`values.account_id`），发布目标
   账号不再参与该断言；跨账号发布继续可用，并有测试钉住。
2. 前端：`/review` 读取 pending 的 `review_etag` / `account_id`，提交时回传
   `expected_review_etag` / `expected_account_id`。
3. 前端：409 护栏失败**不重试**（`useRetry` 增加 `shouldRetry` 谓词），并刷新该条审核的
   最新状态，给出确定性的下一步提示（而不是让运营者对着旧页面反复点）。

## 范围

- 后端改动：`backend/api/routes/review.py`（绑定目标）+ 守卫测试补充。
- 前端改动：
  - `frontend/src/api/reviewGuard.ts`（新，纯函数：构造 guard、解析护栏失败、重试谓词）
  - `frontend/src/types/review.ts`（`PendingReview` / `ReviewDecisionRequest` 增可选字段）
  - `frontend/src/types/error.ts` + `frontend/src/composables/useRetry.ts`（`shouldRetry`）
  - `frontend/src/api/review.ts`（submit 带上重试谓词）
  - `frontend/src/stores/review.ts`（回传 guard；护栏失败后刷新该 thread 的 pending）
  - `frontend/src/views/Review.vue`（护栏失败时给出专用提示）
  - `frontend/src/locales/{zh-CN,en}.json`（新增文案，键集合必须一致）
- 文档：`README.zh-CN.md` 第 26 期表。

## 非目标

- 不改审核状态机、不改 `publish_gate`、不改发布执行器。
- 不做 `workspaceBoundAccountId` / `inspectorFilterAccountId` 的大改：`AccountScopeBar`
  已经是"仅切换查看账号、不翻转工作区 active 账号"的模型，本期只接线，不重构。
- 不引入新的网络调用（护栏失败后的刷新复用既有 `getPendingReview`）。

## 行为约定

- 两个字段都是**可选**：老客户端不传 → 后端行为不变（`assert_account_binding` /
  `assert_review_etag` 对空期望值直接放行）。
- pending 里没有 `review_etag` 时前端不发该字段，避免把 `undefined` 变成空串而误判。
- 护栏失败后：store 重新拉取该 thread 的 pending（成功→更新队列里的 etag；`ERROR_REVIEW_NOT_PENDING`
  →从队列移除，说明另一端已经处理完），错误原样抛出给视图，由视图给专用提示。
- 只有 `ERROR_REVIEW_DECISION_INVALID` 被识别为护栏失败；其余错误保持既有重试策略。

## 验收标准

- 后端：`tests/unit/api/test_review_submit_guards.py` 覆盖"跨账号发布不被绑定断言拦下"
  与既有两种 409；既有 review 相关测试全绿。
- 前端：`reviewGuard` 纯函数测试（构造 / 解析 / 重试谓词）≥ 8 条；
  store 测试覆盖"提交带上 etag 与账号"、"护栏失败后刷新且不重试"、"另一端已处理→出队"；
  `useRetry` 增加 `shouldRetry` 用例。
- `npm run test:run`、`npm run type-check`、`node scripts/check-i18n.mjs` 全绿；
  后端 `ruff check` / `ruff format --check` / `mypy --python-version 3.12 backend` / 全量单测绿。
- `README.zh-CN.md` 第 26 期表 + 一段说明"为什么绑定断言的比较对象是工作流账号"。
