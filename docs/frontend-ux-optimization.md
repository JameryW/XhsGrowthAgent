# 前端交互体验说明

本项目的前端以“下一步动作明确、状态来源单一、移动端路径完整”为交互原则。下面记录当前入口、状态和自由创作工作区的行为，避免新增页面时重新引入死链或账号上下文丢失。

视觉语言与动效规范见 [前端说明](../frontend/README.md) 与 [Atelier 组件/性能约定](../.trellis/spec/frontend/component-patterns.md)：暖纸画布、墨色文字、朱砂/松石/琥珀语义色和合成层动效已覆盖公开页与登录后工作区，亮暗主题共用同一套暖色体系。

## 信息架构与路由

| 入口 | 路径 | 交互约定 |
|------|------|----------|
| 开始创作 | `/start` | 首屏欢迎区说明创作目标，展示当前账号上下文和“配置 → 确认 → 创作”三步 cue；趋势/Brief 模式确认后启动，自由创作进入 `/tui?mode=free` |
| 工作台 | `/dashboard/:threadId?` | 可通过历史记录深链打开指定工作流；状态 Hero 按空闲/运行中/等待输入或审核/完成/错误切换标题、进度和 CTA，下一步卡片优先提示待处理动作 |
| 内容审核 | `/review/:threadId?` | 可深链打开指定审核项；展开卡片后底部操作栏保持可见 |
| 增长 | `/analytics`、`/evaluation` | 统一从移动端“更多”访问；页面显示当前账号、周期或评估上下文 |
| 历史 | `/history` | 查看、恢复、回放工作流；空状态的“返回首页”回到工作台而不是重新开始；列表按 offset 分页（每页 50）“加载更多”，并显示已加载/总数与到底完成态 |
| 设置 | `/settings?tab=...` | 桌面端侧栏、窄屏横向标签；账号和系统配置保持独立 |
| 帮助 | `/help` | FAQ、快捷键和反馈报告；反馈复制到剪贴板，不使用未配置的邮箱地址 |
| 自由创作 | `/tui?mode=free` | 需要登录；终端保留命令能力，顶部提供建议、草稿、帮助快捷操作，并展示当前 XHS 账号 |

桌面侧栏展示品牌、当前工作区状态、开始创作主行动，并将工作台/审核归入“工作区”、分析/评估/历史归入“洞察与历史”；当前账号、赛道、实时连接状态和设置入口集中在底部上下文卡。当前路由使用图标底色、左侧渐变标记、文字层级和箭头共同表达，不只依赖颜色；待审核状态会在审核入口显示提示标记。平板保留折叠图标和 tooltip/aria-label。移动端底部保留创作、工作台、审核，增长相关入口统一收纳在“更多”菜单，菜单顶部同步展示当前账号和连接状态。语言切换在桌面侧栏之外还需覆盖窄屏：移动端“更多”菜单与平板底栏均提供语言切换入口。

## 首屏体验与状态层级

- `/start` 的欢迎 Hero 先回答“现在可以做什么”，右侧显示所选账号和绑定赛道；账号未选定时明确提示选择账号。配置表单以三步 cue 固定用户位置，三种模式卡片同时展示适用场景和当前选中状态。
- 创作表单的主行动保持单一且占据卡片底部；模式、账号、主题等核心配置先展示，高级选项默认收起。模式卡片和快捷入口在窄屏使用可换行布局，按钮触控高度不低于 44px。
- `/dashboard` 首屏先渲染状态 Hero 和进度条，再渲染下一步卡片、时间线与阶段产物：空闲引导开始创作，运行中展示实时进度，等待输入/审核突出用户行动，完成提供历史入口，错误提供恢复路径。回放模式使用历史快照层级，不把快照误标为已完成。状态来源仍是 `workflowStore.effectiveState`，不改变工作流 API 语义。首屏 CTA 保持层级唯一：nextAction 卡片是唯一主行动，状态 Hero 只展示状态与进度，不再重复放置 CTA；完成弹窗的产物计数来自真实工作流状态，帖子链接缺失时明确显示不可用，回放快照不提供“再来一篇”。
- 工作台运行中会在有 `agent_timeline` 起始时间时显示当前 agent 的累计时长；ETA 只有在已有完成 agent 样本时显示，并明确使用“约”语义。Ripple 高频进度按 job 保留最新事件、每 200ms 批量更新，避免整棵视图树随每条 WS 消息重渲染。
- Hero 只使用颜色和图标增强信息层级，动效不是理解状态的必要条件；新增过渡遵循 `prefers-reduced-motion` 降级原则。

## 公开页与洞察页约定

- Showcase 列表按 20 条分页，加载更多沿用当前筛选上下文，并显示“已加载 X / 共 Y”与到底完成态（计数区域用 aria-live 播报）；Showcase/Replay 在路由进入时同步 `title`、description、OG 和 Twitter meta，语言切换时更新。
- Replay 选择步骤后会在浏览器空闲时间预取下一步详情；预取失败不打断当前步骤，所有请求仍使用 AbortController 和缓存过期策略。
- Replay 的主结果网格属于首要证据，不要给整个高度超过移动视口的网格套用按可见比例触发的 `v-reveal`；否则首屏只露出局部时可能整块保持透明。可对网格内的次级装饰或单个卡片做懒显，但结果标题、状态和首个结果必须立即可见。
- Analytics 的互动图表在无数据时显示可见空态、提供双语屏幕阅读摘要；趋势点可见，表格 shares 与图表口径一致，并支持导出当前账号周期的 CSV。趋势图基于最近 ≤20 条已加载笔记计算，与互动图（服务端周期总量）口径不同，页面上必须注明这一差异，避免被读作同一指标。
- Evaluation 雷达只展示加权维度，使用固定顺序和 rationale/weight tooltip；无匹配筛选结果与真实空列表分开表达：筛选无结果提供一键清除筛选，真实空列表带下一步 CTA，窄屏雷达降低高度。

当前五页的错误恢复统一使用 `components/ErrorState.vue`：公开页通过
presentational props 保留各自重试语义，Dashboard 仍由 workflow/error store 适配；不要再新增
独立错误卡。Dashboard 的内容骨架需要同时说明当前工作流阶段，草稿和版本卡使用主题表面而不是
单一蓝色语义。Analytics 的周期摘要以服务端 delta 为准，表格排序使用原始数值，并通过行点击
打开单篇详情；已有数据刷新失败时保留旧数据并明确标记为 stale。

## 状态与错误恢复

- `realtimeStore.connectionStatus` 是实时连接状态的唯一来源。连接中/重连中显示轻量提示；已断开时由受控的离线恢复条提示，不再同时渲染浏览器离线条和连接卡片。
- API 错误的“重试”只刷新当前 `threadId`。没有当前工作流时才回到开始创作，不会隐式创建默认工作流。
- 历史记录、评估和分析的空状态需要区分“没有数据”和“加载失败”，并提供原因和下一步动作。
- 账号列表加载失败或为空时，创作表单显示错误/空态并提供重试与账号管理设置入口，不得静默回退 `default` 伪账号。
- 账号上下文必须来自 `accountsStore.activeAccount` 或创作表单显式选择；自由创作工作区只使用 XHS 账号 ID，不使用控制台用户 UUID。

## 可访问性与响应式

- 主要按钮和移动端菜单项使用至少 44px 的触控高度。
- 所有弹窗统一具备 `role="dialog"`、`aria-modal`、Escape 关闭与焦点管理（复用 `useFocusTrap`：打开时聚焦主操作、关闭后还原焦点），适用范围含帮助/快捷键面板、ConfirmStartModal、Review 发布弹窗、WorkflowTabBar 关闭确认框；引导找不到异步目标时会明确提示，而不是绘制空高亮框。
- 设置标签在窄屏横向滚动，审核操作栏在展开卡片底部保持可见；吸底操作栏在移动端需抬高避开 MobileTabBar：`bottom-[calc(4.5rem+env(safe-area-inset-bottom,0px))] md:bottom-0`。
- reduced-motion 降级分两层：旧工具类与全局动画仍由 `main.css` 的 `@media (prefers-reduced-motion: reduce)` 块兜底（`animate-pulse`/`animate-spin`、`mesh-drift-3`、`scale-bounce-animation`、Review 加载 `.spin`、modal 等）；Atelier 新增动效必须在所属样式块同时提供降级（`atelier.css` 的 `.studio-btn/.studio-card-hover/.studio-rise`，以及 Showcase/Home/Dashboard/WorkflowNode/PageTransition 的 scoped 块）。连续动画用 `v-motion-pause` 在离屏时暂停，`v-reveal` 在减少动态效果下跳过隐藏态，`v-spotlight` 对粗指针/减少动态效果保持惰性；JS 的平滑滚动继续通过 `useReducedMotion` 选择 `behavior`。
- `AppIcon` 在无 `ariaLabel` 时默认 `aria-hidden`（装饰性图标不进无障碍树），只有显式给出标签才暴露 `role="img"`。
- 所有模板文案都进入 `en.json` 和 `zh-CN.json`。AgentTUI 的终端输出属于 ANSI 渲染域，仍需通过 `t()` 生成可见文案。

## 主题、暗色与层级约定

- 主题切换默认三态循环 light → dark → system（`themeStore.toggle()`），ThemeToggle 用 Sun/Moon/Monitor 图标区分，aria-label 走 `theme.light/dark/system`。**首页例外（2026-12-26）**：公开 Showcase `/` 与登录后开始创作 `/start` 使用 `<ThemeToggle binary />`，只保留暗色 / 亮色两态，默认暗色；`themeStore.ensureHomeTheme()` 在首页把未解析的 `system` 提升为明确暗色，显式浅色/暗色选择保留，`index.html` 早启动脚本保证首屏前即为暗色。其他页面仍维持三态循环。
- 暗色模式：新组件必须使用自身的显式 `dark:` 变体或 `--studio-*` Token，不得依赖 `main.css` 末尾 `html.dark` 全局重映射兜底层。该层规则带 `!important`，会压制组件里同属性的 `dark:` 变体——若元素同时带被重映射的基础类和自己的 `dark:` 意图，给该元素加 `dark-explicit` 标记类即可豁免重映射。全部 views 与组件已于 2026-08-02 完成迁移（约 1400 处标记）；2026-12-26 又把重映射层内的冷色 slate/teal/violet/rose 字面量全部替换为 Atelier 暖色对应值，消除了审核展开面板等旧子节点在暗色下露出深蓝/靛紫的问题。重映射层只兜底无 `dark:` 变体的遗留元素；不得向其中新增规则，除非在注释里说明服务的遗留页面。
- z-index 一律使用 `tailwind.config.js` 的语义 token（`z-base/sticky/overlay/dropdown/modal/toast/chrome/max`），禁止 `z-[...]` 魔法值和裸数字层级；token 与使用场景见 `.trellis/spec/frontend/component-patterns.md`。
- 已知陷阱：scoped 样式里的 `:global(html.dark) .x` 在本工具链编译后尾部类名被丢弃，规则从未生效（Navbar、WorkflowTabBar、EvaluationView 的存量已于 2026-08-02 全部修复或移除）。暗色覆盖应写组件自身的 `dark:` 变体或依赖 `dark-explicit` 机制；scoped CSS 需要全局暗色规则时用普通 `html.dark .x` 写法。

## 本地验证

```bash
cd frontend
npm run type-check
npm run i18n:check
npm run test:run
npm run build
```

构建可能报告大 chunk 提示（AgentTUI 包含 xterm/WebGL 依赖），这不是构建失败；需要关注命令最终是否输出 `built`。

2026-08-10 验收记录：前端全量为 66 个文件 / 690 个测试，后端全量为 2157 个测试；
`type-check`、`i18n:check`、`ruff format --check`、`ruff check` 和 `mypy backend` 均通过。
Vite 的 ECharts 手动分包已按实际注册模块拆分，当前构建不再产生 500KB chunk 警告。
公开页浏览器验收仍分为两种证据：默认严格模式要求目标环境 live 列表为空；已有 owner 审批案例的
环境使用 `--allow-existing-public`，该报告会单独记录 live 数量，不能替代空态安全门槛。

最新全量报告（`/tmp/public-ux-audit-current.json`）覆盖 96 个 Showcase/Replay 组合，
serious/critical axe 记录为 0，缓存步骤切换 p75 为 13.82ms，暖导航 p75 为 383.45ms，
`performance_budget_failure_count=0`，发布性能闸门已通过。当前部署有 1 条 owner 已批准的
public case，所以 `live_empty_state_verified=false`；该报告不能替代严格空态安全门槛。报告使用
浏览器时钟、每项 3 次样本中位数并保留原始样本；390/768/1440 的明暗主题人工走查、线上漏斗埋点
owner/运营验收和 Lighthouse/截图归档仍待发布方补齐。

### 2026-12-26 Atelier 视觉与性能验收补充

- 前端全量 **97 个测试文件 / 892 个测试通过**，`type-check`、生产构建与 `i18n:check`（2683 keys）通过。
- `visual-qa.mjs` 已覆盖公开 Showcase / Replay、开始创作、仪表盘、历史记录与自由草稿、数据分析、质量评估、审核展开态、设置全部分栏（含系统配置、公开页监控、安全门禁、台账成熟度、验收看板）及帮助中心；亮暗桌面与移动端全部 0 横向溢出、0 控制台错误。
- 设置页移动端分栏切换/深链会自动将激活分栏居中；验收与公开页监控表格在窄屏保留可横向滚动的 `role="region"` 区域，验收表 `min-w-[640px]` 避免列被压成多行短词。验收状态（`pending` / `in_progress` / `signed_pass`）与发布拒绝原因（如 `human_refusal`、`interlock_incomplete`、`completion_incomplete`）均已完成双语翻译。
- 首页纸感背景（2026-12-26 最终）：公开 Showcase 的固定 `.showcase-atmosphere` 使用中性象牙 / 石墨纸底，叠入四团柔和动态色场——珊瑚、藏红花、松石青、梅紫（`showcase-aura-{warm,gold,pine,plum}`，22 / 25 / 28 / 31 秒，位移至多 2.4rem、缩放至多 1.04、透明度约 0.5–0.94）——以及 28 秒循环平移 22px 的细点纸粒（`showcase-grain-drift`）和很淡的静态同心轮廓环；保留无放射日芒、无旋转图层、无大范围模糊/背景重绘。移动端与减少动态效果保留四色静态层次但停止漂移与纸粒动画。`.showcase-studio` 需 `isolation:isolate` 才能让 `z-index:-2` 的氛围层处在内容之后、页面底色之上。
- 登录后画布：把 `#app` 背景设为透明后，固定且 `z-index:-1` 的 `.liquid-mesh-bg` 在 `html/body` 画布之上、内容之下可见；**不要**给 `.app-shell` 加 `isolation:isolate`，它会让固定移动底栏被困在 z auto 的上下文里，被 Teleport 到 body 的 `.z-dropdown` 菜单遮罩盖住。`app-shell-home` 的开始创作页通过 `.home-atmosphere` 增加同源四色动态光场（`.home-aura-{rose,gold,pine,plum}`，22 / 26 / 29 / 32 秒），英雄光晕 20 秒轻幅律动；移动端与减少动态效果关闭动画但保留静态色场。其余数据页面保持安静的静态纸纹与较低点阵透明度。
- 去棕提色（2026-12-26 最终）：用户反馈高浓度棕色调不自然且单调，最终改为低彩度中性暖灰基色 + 丰富辅助色。亮色画布 `#f7f5f0`、表面 `#fffefb`、墨色 `#24211d`，编辑舞台 `#292724`、侧栏 `#252320`（石墨炭而非巧克力棕）；暗色画布 `#1d1c1a`、表面阶梯 `#292724` / `#35322e` / `#403c36`，舞台 `#2e2b28`、侧栏 `#191816`，文字 `#f8f4ec`、次级 `#ddd6ca`、弱化 `#bcb4a7`。语义色扩展为朱砂 `#df463d` / `#f57b6f`、松石 `#167d70` / `#7bd5c4`、琥珀 `#b47b24` / `#efc370`、梅紫 `#826398` / `#c9a7e3`（亮 / 暗）。`main.css` 旧重映射、`tailwind.config.js` warmStone（`50 #FEFCF9 … 900 #2D2A25, 950 #1D1B18`）与 `theme-color` 同步；关键文字与填充按钮对比度 4.55:1–15.52:1（WCAG AA）。填充主按钮使用独立 `--studio-accent-fill`（`#cb4339` / `#cf3d34`），避免亮朱砂白字对比不足。
- 最终配色与四色动效的生产预览性能（fixture 数据，1440×1000 headless Chromium）：Showcase 165.0 FPS、开始创作 165.1 FPS、仪表盘 165.0 FPS，滚动帧间隔最大 6.3–7.7 ms，悬停最大帧间隔 6.2–18.1 ms，主题切换 31.6–51.6 ms（浅→深）/ 20.1–23.1 ms（深→浅），无长任务，三页 CLS 均为 0。历史 165.1 FPS、数据分析 166.1 FPS、完整展开审核页 121.0 FPS 的上一轮样本保持一致。最新动效规范、阈值与测量表见 [前端说明](../frontend/README.md)。
- 继续优化 · 主视觉多色内发光与触感高光：在公开 Showcase `.hero-stage` 内加入 `.hero-stage-glow-{gold,pine,plum}` 三团柔光（基础珊瑚光 + 琥珀 / 松石 / 梅紫，20 / 24 / 27 / 30 秒）；登录后开始创作 Hero 同步 `.home-hero-glow-{gold,pine,plum}`（20 / 24 / 26 / 29 秒）。只使用 `translate3d`、`opacity` 与 ≤1.04 的轻幅缩放，使颜色在深色主面板内也可见且保持文字干净；移动端 `max-width:639px` / `640px` 与 `prefers-reduced-motion` 下全部停止并清除 `will-change`。`.studio-card` 与 `.studio-card-stage` 增加细微 inset 顶部高光，与中性表面形成更清晰的触感层。运行时探针确认 Showcase / Home 各四层 glow 的 transform 与 opacity 持续变化，移动端均为 `animation:none`、`will-change:auto`；收敛后复测 Showcase / 开始创作 / 仪表盘均 165.0 FPS、CLS 0、无长任务，悬停最大帧间隔 18.2 / 36.3 / 6.2 ms，主题切换在开始创作页为 40.7 / 23.8 ms（浅→深 / 深→浅），仪表盘 18.5 / 12.1 ms。
- 继续优化 · Hero 指针跟随柔光：新增 `directives/pointerGlow.ts`（`v-pointer-glow`），挂载在公开 Showcase `.hero-stage` 与开始创作 `.home-hero`。Hero 内预绘制 `.pointer-glow-layer` 多色柔光，细指针进入渐显，`pointermove` 仅以 rAF 节流写入相对中心的 `--pgx/--pgy` 并 `translate3d` 平移，离开 Hero 渐隐并移除 `will-change`；不绑定 Vue 响应式状态、不重绘渐变。触屏/粗指针或减少动态效果下完全不安装监听器，键盘用户不受影响。Playwright 实测桌面偏移随指针更新且 `opacity:1`，移动触屏无激活类/无变量。新增 MotionPrimitives 两项单测覆盖偏移与跳过策略。含交互光层后复测 Showcase / 开始创作 / 仪表盘均 165.0 FPS、CLS 0、无长任务，悬停最大帧间隔 18.2 / 24.1 / 6.3 ms，开始创作主题切换 31.0 / 15.2 ms、仪表盘 24.3 / 12.2 ms。
- 继续优化 · 工作区色调光晕：`PageHeader` 将 `--page-tone` 与 `--page-tone-soft` 内联到 `<header>`，`.studio-page-header::after` 使用本页语义色（粉 / 青 / 紫 / 琥珀 / slate）的柔光在右上角做 26 秒 `translate3d` / `opacity` 漂移（最大约 1.4rem、缩放 1.035），并叠加一丝 teal 冷光；页头挂载 `v-motion-pause`，离屏自动暂停，`max-width:639px` 或减少动态效果下只保留静态色调。Dashboard `.dash-hero` 加 `isolation:isolate`，主光晕 `::before` 改为读取 `--dash-tone-soft`（松/金状态显示对应底色），并增加 `::after` 互补 teal/plum 柔光，24 秒轻幅交错；移动端与减少动态效果关闭两团光晕。`PageHeader.spec.ts` 覆盖 tone CSS 变量。运行时探针确认 Analytics 页头动画持续变化、滚动 1161px 后 `motion-paused` 为 true、`prefers-reduced-motion` 下 Showcase 的 Hero 光晕 / 四色极光 / 纸粒全部为 `none`。视觉验收覆盖仪表盘、历史、分析、审核、设置、首页及移动端，全部 0 溢出 / 0 脚本错误。逐页性能样本：开始创作 165.1 FPS、Dashboard / History / Analytics 均 165 FPS、Review 122.7 FPS；Showcase 在宿主高负载下 157.9–165 FPS 波动，但与改动前同机基线一致且无长任务、CLS 0。
- 展示页扩内容（2026-12-27）：新增 `components/showcase/WorkflowTheatre.vue` 六阶段交互流程展区（6 色语义标签、`role=tablist` / `role=tab` / `role=tabpanel`、roving tabindex、方向键与 Home/End 在首尾循环、Enter/Space 点击、`Transition stage-swap` 淡入上移；每阶段展示关键输入 / 阶段产出 / 人的决定及案例回放锚点）、`FeatureGallery.vue` 三种创作方式插画展卡（CSS 绘制趋势柱 / Brief 勾选单 / Agent 终端；趋势柱呼吸 4.6s、终端光标闪烁 1.45s，`v-motion-pause` 离屏暂停，移动端与减少动态效果静态；卡片沿用 `v-reveal` / `v-spotlight` / `.studio-card-hover`）、以及末尾 4 条原生 `<details>` 公开阅读指南。新增顶部桌面导航「特色展示」「精选案例」锚点（820px 以下收起）；`goCreate` 新增 `features` 位置，主按钮追踪来源。中英文新增 87 个 key（2542 → 2629）。新增 `Showcase.spec.ts` 2 项行为测试（标签点击 / ArrowRight、三卡 + 指南 + CTA）与 `PageTransition.spec.ts` 1 项沉浸式路由淡入测试。顺带修复扩展后暴露的首屏 CLS：`PageTransition` 的 `fade-slide` transform 让固定 `.showcase-atmosphere` 在路由进入动画结束时从 wrapper 包含块跳回视口（0.354）；`showcase` / `replay` 改用仅 opacity 的 `page-fade`，工作区仍 `fade-slide`。Chrome 首次加载源追踪确认 shifts 清空，之后 Showcase `cls` = 0。角色/键盘/滚动验证通过，亮暗桌面与触屏移动端 0 横向溢出、0 脚本错误；新增内容 DOM nodes 327 → 621，布局 shift 修复后纯净样本滚动仍 165 FPS、加载约 0.31s、无长任务。
- 全站双语补全（2026-12-27）：`LanguageSwitcher` 全新双按钮 / 紧凑单按钮（`compact`，`tone=default|sidebar|onDark`），接入 Showcase / Replay 公共导航、Login / 404 的 App 悬浮控件、工作区 Navbar / MobileTabBar、AgentTUI 状态栏；移动公共页收起导航 CTA 为紧凑语言按钮让位，Replay 移动端将文字 CTA 收为带 `aria-label` 的原生 `ExternalLink` 图标按钮。`App.vue` 新增所有路由的本地化 `document.title`，`index.html` 首屏前应用 `language=en` 的 lang/title。修复英语懒加载下 Showcase / Replay SEO 标题不刷新（改为监听已解析翻译 computed）与 vue-i18n 把 `|` 当复数分隔符截断品牌（改成 `·`）。新增 `utils/niche.ts` 翻译 14 个预定义垂类 + 别名，显示翻译、提交规范值；Navbar / Home / 工作流表单 / 确认弹窗 / 账号设置 / 创作者数据面板全部接入。`utils/localizedBuiltins.ts` 与新增 locale 文案覆盖 31 个安全门描述、内置验收门标题 / 负责人 / 催办 / 豁免摘要；未知值透传。清掉 Ripple 降级提示、快捷键面板、QR alt 与 aria 标签中的硬编码。新增 `tests/i18n-coverage.spec.ts` 4 项；全量 95 文件 / 886 测试；i18n 2672 keys。Playwright 逐页 EN 巡检 19 路由 + TUI；核心页亮暗桌面 9 页、移动 7 页 0 溢出 / 0 脚本错误。
- 配色继续优化 · 珠光纸 × 茄墨（2026-12-27）：在「不太暗、不泛棕、低彩度基色 + 丰富点缀」原则上，把中性暖灰基色整体微调为更通透的珠光粉象牙与低彩度茄紫墨炭：亮色画布 `#faf6f4`、纸面 `#fffdfc`、墨色 `#282127`、舞台 `#302a35`、侧栏 `#2a252f`；暗色画布 `#211e26`、表面 `#2d2932` / `#39343f` / `#443d49`、墨色 `#fbf3f7`、次级 `#e4d8e0`、弱化 `#c9bac5`、舞台 `#34303a`、侧栏 `#1c1921`。朱砂加深为亮色 `#cf3931`（在珠光纸上的对比度 4.57:1）、暗色珊瑚提亮 `#ff897c`；松石 `#157d70` / `#87dccc`、琥珀 `#b17a23` / `#f3ca80`、梅紫 `#7f5b98` / `#d3b0ec`、新增海青 `#1f758c` / `#8edaf0`。`atelier.css`、`main.css` 历史重映射、`tailwind.config.js` warmStone / 语义色、`theme-color` 与 Showcase 固定氛围底色 / 四色极光 RGB 同步；暗色把暖灰底换成更有个性的梅紫墨色但不加深整体明度，亮色用粉调珠光纸替代偏灰米色。明暗关键文字 / 填充按钮对比度：亮色正文 14.62:1、弱化 4.73:1，暗色正文 15.07:1、弱化 8.85:1，暗色珊瑚 / 金 / 梅紫 / 海青在画布上 7.14 / 10.62 / 8.75 / 10.51:1，填充主按钮白字 4.77:1。保留既有四色光场、纸粒、pointer glow、工作区页头色调光晕、全部合成层动效与 reduced-motion 降级，未新增动画或资源。核心页亮暗桌面 9 页及移动端 7 页视觉验收 0 溢出 / 0 脚本错误，TUI 暗色终端保持东京夜蓝紫独立配色。
- 视觉氛围再进阶 · Atelier Lumen（2026-12-27 最终）：在珠光纸 × 茄墨基色上继续增加「色彩光感 + 材质细节」。App 的 `.liquid-mesh-bg` 对除 Start / TUI 外的全部路由（Dashboard、Analytics、Review、History、Evaluation、Settings、Help、Login、404）挂载 `.workspace-atmosphere`，四团 `.workspace-aura-{rose,gold,pine,plum}` 以 30/34/37/40 秒节奏仅用 transform / opacity 缓慢漂移（位移 ≤1.7rem、scale ≤1.04，浅色 α .22–.24、暗色 α .14–.16），在珠光底上形成可见但不干扰正文的珊瑚 / 琥珀 / 松石 / 梅紫环境光；`max-width:639px` 与 `prefers-reduced-motion` 全部 animation:none、静态 opacity .62、will-change:auto。`.studio-card` 增加微弱的珊瑚→透明 + 松石或梅紫→透明双对角釉面；PageHeader 新增按路由色调渐隐的 2px 底部色彩索引线（`::before`），图标块增加内高光与色调投影；Dashboard `.dash-hero` 接入 `v-pointer-glow`（cursor 跟随的四色珠光，透明度低于 Home 保持文字清晰），开始创作三张 `.mode-card` 接入 `v-spotlight`。运行时探针确认四条 aura 的 transform / opacity 在 Dashboard 持续变化、Dashboard 指针进入后 `pointer-glow-active` 且 `--pgx/--pgy/-opacity` 生效、第二张模式卡 spotlight-active 且 `::before` opacity 1；触屏与 reduced-motion 的 aura 均 animation none。顺带清除旧强调色残留：PageHeader tone、MetricCard 紫色、EngagementChart / TrendChart 色板、FeatureGallery / WorkflowTheatre 六色 tone、public-pages spotlight、Home hero glows 全部同步为珠光茄墨色票，并更新 PageHeader 单测断言。全量 95 文件 / 886 测试、类型检查、生产构建、i18n 2672 keys 通过；核心页亮暗桌面、移动端视觉验收 0 溢出 / 0 脚本错误。最终纯净样本（宿主负载约 7%）：Showcase / 开始创作 / Dashboard / Analytics 滚动均 165.0–165.1 FPS，滚动最大间隔 6.3–7.9 ms，CLS 分别 0 / 0 / 0 / 0.002，无长任务；Dashboard 运行时探针确认环境光与指针柔光生效。
- 亮色减暗专项（2026-12-27 最终）：用户反馈「亮色模式下，暗部太多了」。将亮色的大块深色面板系统性改为浅色纸面与柔和粉彩：亮色 `--studio-sidebar*` 改为珠光侧栏 `#fbf5f4`（raised `#fffdfc`、ink `#282127`、muted `#5f535b`、faint `#74666e`），Navbar 增加完整 `html:not(.dark)` 覆盖；Home Hero、Showcase 首屏 Hero 和精选档案 `.featured-side`、Login 品牌舞台、Dashboard 下一步行动条全部改为珠光粉象牙 → 淡珊瑚 / 薄雾梅紫 / 薄雾松石的浅色渐变，文字切换为墨色 / 次墨 / 色墨，保留四色光场、pointer-glow、圆环与网格，但降低为柔光。亮色 `.studio-btn-ink` 由深墨改为梅紫主按钮 `#7f5b98`（白字 5.28:1）、AccountScopeBar 选中账号与 Showcase / Replay 活动筛选改为浅珊瑚底、StatusFilterBar 选中状态改为浅松石底，减少“黑色药丸”的视觉重量。暗色模式仍保留原茄墨舞台、侧栏与深色操作按钮，全部覆盖限定 `html:not(.dark)`。对比度实测：侧栏正文 14.56:1、次要 6.77:1、弱提示 4.87:1；浅色 Hero 墨色 14.86:1、色墨 6.83:1、次墨 7.63:1。亮色桌面 10 个核心页 + 移动端 7 个核心页、暗色桌面 8 个核心页视觉验收 0 溢出 / 0 脚本错误，暗色截图确认观感保持不变；全量测试 95 文件 / 886 通过。
- 暗色去灰专项 · 午夜靛紫（2026-12-27 最终）：用户反馈「暗色模式下有点灰蒙蒙的感觉，优化」。暗色从低彩度暖紫灰茄墨升级为更有蓝紫饱和度的午夜靛紫：画布 `#1c1930`、deep `#131122`、表面 `#2e2948` / `#29243f` / `#373050` / `#453d64`，墨色 `#faf4ff` / `#e3d9f4`、弱化 `#c8bde0` / `#a498c0`，边框 `rgba(231,218,255,.18)` / `.32`，靛蓝黑阴影；舞台 `#2d2848`、侧栏 `#151327` / raised `#2d2749`。五色强调更新为珊瑚 `#ff8f83`、松石 `#83e3d1`、琥珀 `#f6cc7e`、梅紫 `#d7b1f3`、海青 `#84dff7`；暗色 Home / Showcase / workspace aura 与 Hero glow 提高彩度及透明度，Showcase 暗色底改为靛紫渐变，卡片釉面 / 顶部高光更清晰。修正 137 个 `html.dark` 重映射块（仅暗色块内替换，避免误改 `:root` 亮色 token）与 Tailwind warmStone 800–950 为靛紫，Review 等 `dark-explicit` 输入框由暖灰改为靛紫表面；AccountScopeBar 深色 workspace 徽章的默认白 pill / amber pill 分别使用深松墨与浅松墨保证对比。`theme-color` / 主题 store 同步 `#1c1930`。亮色减暗成果保持不变，亮色桌面 10 页回归无影响。对比度：暗色墨 / 画布 15.80:1、弱化 / 表面 8.33:1、faint / raised 4.60:1、暗色五色强调 7.72–11.27:1、主按钮白字 4.81:1。暗色桌面 19 个路由、暗色移动端 6 个核心页 0 溢出 / 0 脚本错误；Showcase / 开始创作 / Dashboard / Analytics 滚动 164.9–165.2 FPS、无长任务；全量测试 95 文件 / 886、i18n 2672 keys、类型检查与构建通过。
- 暗色交互材质统一（2026-12-27 续作）：解决暗色版中仍显突兀的纯白选中药丸与白底墨字按钮。AccountScopeBar 默认选中在暗色下用珊瑚柔光底 / `#ffd0c9` 字 / 亮珊瑚描边（文字对比约 8.4:1），工作区小徽章改为松石柔光 / 薄荷字，避免白药丸上的浅字低对比；琥珀选中保持金调配浅字。StatusFilterBar 选中态改为松石柔光 / 薄荷字（约 9.4:1）并提高计数清晰度；Showcase 活动筛选改珊瑚浅底；Replay 的深色活动视图按钮（Tailwind `dark:bg-white`）覆盖为珊瑚浅底 / 浅珊瑚字 / 细内描边。暗色 `.studio-btn-ink` 改为梅紫实色 `#7952a3` + 白字（5.74:1），hover `#8560b0`，与亮色 `#7f5b98` 遥相呼应，替代大片白底按钮。亮色规则全部保留，暗色选中态截图在 History / Evaluation / Review / Replay / Settings 中确认统一，无溢出与脚本错误；全量 95 文件 / 886 测试通过。
- 重新定色 · Harbor & Honey（2026-12-27 最终）：用户反馈「配色不好看，重新优化」。放弃紫调与珊瑚红主导，改为海岸编辑风：港湾蓝 `#1d6a8a`（暗 `#79d0ea`）为主强调，蜂蜜金 `#a66f1f`（暗 `#f1c56f`）辅助行动、海玻璃松石 `#247a6d`（暗 `#76d9c3`）、暖陶土仅保留给警示；亮色海盐瓷白 `#f5f7f4` / 白表面 `#fffefc` / 港湾墨 `#17272f`，暗色海军蓝 `#132b3a` / 表面 `#1a3748` / raised `#23475c` / soft `#1d3e51` / strong `#2b5269` / 墨 `#f5fafb`。同步 `atelier.css`、`tailwind.config.js`、`main.css`、组件硬编码、`theme-color` 与全部亮暗截图；保留既有动效、布局与双语。对比度：亮色正文 14.25–15.23:1、弱化 4.87:1、填充主按钮白字 6.58:1；暗色正文 13.91:1、弱化 / 表面 7.73:1、暗色天蓝 / 金 / 松 / 陶土 8.38 / 9.03 / 8.7 / 6.97:1、蜜金按钮深字 9.47:1。桌面亮暗各 10 页及后续全量回归 0 溢出 / 0 脚本错误，全量 95 文件 / 886 测试通过。
- 多套配色动态可选（2026-12-27）：在 Harbor & Honey 基础上新增 Cedar（雪松绿 × 杏桃）、Camellia（山茶红 × 香槟）、Nocturne（曜石青 × 薄荷）三套完整亮暗色板，共 4 × 2 = 8 套主题。`stores/theme.ts` 增加 `palette` / `PALETTE_PRESETS` / `setPalette` 并持久化 `xhs-palette`，`data-palette` 驱动 `atelier.css` 中 343 行变量覆盖，`index.html` 首屏前应用并同步 `theme-color`；四色预览、描述与 ARIA 文案入双语 locale（2672 → 2683）。新增 `PalettePicker.vue`：桌面/移动的 Showcase、Replay、登录/404、侧栏/更多、TUI 均有触发按钮；Teleported 菜单支持 roving focus / Arrow / Home / End / Escape 还原焦点 / 外部点击关闭，四格色样即时预览。主导硬编码色替换为 `var(--studio-*-rgb)`，ECharts 通过 `cssColor` / `cssRgba` 读取计算样式并依赖 palette 重算。实测 8 个 /start 组合（4 色板 × 明暗）token 与背景生效、无溢出；UI 点击 cedar 后 accent=#79d9b0、背景 rgb(16,39,32)、刷新后保持且 meta=#102720；移动端亮暗核心页 0 溢出。新增 palette/theme 测试共 3 项，全量 96 文件 / 889 通过；四套配色对照见 docs/assets/readme/color-schemes.png。
- 图标系统重设计（2026-12-27）：新增 `BrandMark.vue` 双帆 + 潮汐线 + 蜂蜜金太阳矢量标志，替换侧栏 / Showcase / Login / 开始创作 / 确认弹窗的通用 Rocket / BookOpen 品牌占位，并重绘 `public/favicon.svg` 为深蓝渐变 Harbor Mark；新增 `icons/harborGlyphs.ts` 54 个自绘 24px 图标（1.7px 圆头描边、低透明双色墨、自绘 Rocket / Sparkles / Settings / Palette / AlertTriangle 等高频图形），`AppIcon` 对稀少工具图标保留 Lucide 1.7px 回退并补齐 User / Info / Download / ScanText / Link / Settings2 / Image；接口（size/variant/animate/ariaLabel）不变，颜色随四套色板变量自适应。新增 HarborIcons 3 项测试，全量 97 文件 / 892 通过；六核心页亮暗桌面视觉验收 0 溢出 / 0 脚本错误，图标总览 docs/assets/readme/harbor-icons.png。
