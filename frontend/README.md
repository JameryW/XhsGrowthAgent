# Personal Growth OS Frontend

Personal Growth OS（个人增长操作系统）的 Vue 3 前端：承载**公开只读产品展示**与**登录后的个人增长驾驶舱**——认知捕获与 `/brain`、多渠道工坊与 `/review`、`/audience` 数字分身、`/analytics` 四维复利计分卡、`/settings` 治理与数据主权，以及 `/start` 与 `/tui` 创作入口。
公开展示与主绑定入口聚焦 8 个主流渠道：小红书、X（Twitter）、红果短剧、抖音、哔哩哔哩、知乎、微博与微信公众号；每个渠道使用独立的平台图形标识（`PlatformMark`），公开 Showcase 内含 8 渠道矩阵。原有本地导出与知识库适配器继续保留用于兼容和高级工作流。
公开 Showcase 另含工作台实景展区（`#workspace`）：由 `scripts/visual-qa.mjs` 的确定性 fixture 生成 5 张当前界面的深色截图（仪表盘、审核、复利分析、渠道治理、工作流历史），存放于 `src/assets/showcase/` 并由 Vite 哈希输出到 `/assets/`，在页面明确标注「演示数据 / 虚构演示数据」。
界面统一采用 **Atelier · Harbor & Honey（港湾蓝 × 蜂蜜金）** 设计语言：清透海盐白 / 海军蓝表面、港湾蓝主色、海玻璃松石与蜂蜜金辅助色、暖陶土警示色，配细腻墨色文字与衬线展示标题。亮色以瓷白纸面、浅蓝侧栏与柔光主视觉为主；暗色以通透海军蓝、清晰明度阶梯与蜂蜜金行动按钮提升质感。亮色与暗色共享一套 Token 和组件原语，不使用高浓度棕色、紫色或灰蒙叠层。

![Personal Growth OS Atelier 产品导览](../../docs/assets/readme/product-tour-overview.png)

## 技术栈

- **Vue 3.4** + Composition API + TypeScript 5
- **Vite 5** 构建与开发服务器
- **Tailwind CSS 3.4** + 自定义 Atelier Token
- **Pinia 2** 状态管理、**Vue Router 4** 路由与异步页面
- **vue-i18n 9**（`zh-CN` / `en` 完整同步）
- **ECharts 5**（趋势图、互动构成、雷达等按需加载）
- **xterm.js**（仅自由创作 TUI 按需加载）
- **Vitest 3** + `@vue/test-utils` 单元测试

## 开发与构建

```bash
cd frontend
npm install

npm run dev          # http://localhost:3000
npm run build        # vue-tsc + vite build → dist/
npm run preview      # 本地预览生产构建

npm run type-check   # vue-tsc --noEmit
npm run test:run     # 单次全量单元测试（CI/验收用）
npm run test         # watch 模式
npm run i18n:check   # 校验中英文 key 一致性
```

需要验证真实生产表现时，使用 `vite preview` 提供的构建产物，而不要只看 dev 服务器：

```bash
npm run preview -- --host 127.0.0.1 --port 4174 --strictPort
```

## 目录结构

```text
frontend/
  scripts/
    check-i18n.mjs     # i18n key 一致性校验
    blood-browser.mjs  # 无头 QA 的 Blood Browser 启动器（CDP 客户端仍为 playwright-core）
    visual-qa.mjs      # fixture 驱动的亮暗/移动端视觉验收
    perf-audit.mjs     # 生产构建滚动、悬停、点击、主题切换性能审计
  src/
    api/               # 业务 API 客户端（workflow / review / analytics / system…）
    components/        # 页面组件与可复用视觉原语
      settings/        # 设置分栏：账号、系统配置、公开页监控、安全门禁、成熟度、验收
      review/          # 审核只读提示：知识缺口、冲突证据、记忆事实等
      dashboard/       # 状态 Hero、节点、时间线、内容卡、下一步行动
      history/         # 工作流历史与自由草稿抽屉
      evaluation/      # 评估总览、雷达与诊断
      charts/          # ECharts 封装
      skeletons/       # 页面级骨架屏
    composables/       # 焦点陷阱、动画、主题图表、移动断点、账号浏览等
    directives/        # v-reveal、v-spotlight、v-motion-pause
    locales/           # zh-CN.json / en.json
    realtime/          # WebSocket 与事件恢复
    router/            # 路由表、鉴权与过渡配置
    stores/            # Pinia：auth / theme / workflow / review / accounts / realtime…
    styles/            # main.css / atelier.css / public-pages.css / cards.css
    types/             # 领域类型
    utils/             # 预取、格式化、交互遥测、账号作用域等
    views/             # 路由页面
  tests/               # 单元与集成测试
```

## 页面说明

| 页面 | 路径 | 访问 | 功能 |
| --- | --- | --- | --- |
| 公开案例展示 Showcase | `/` | 无需登录 | 六阶段可交互特色流程展区、三种创作模式插画展卡、阅读指南、精选案例、能力索引条、案例筛选与分页、精选档案与回放入口。 |
| 公开工作流回放 Replay | `/replay/:publicId` | 无需登录 | 按阶段查看关键步骤与结果证据；支持明暗主题与窄屏时间线。 |
| 登录 | `/login` | 公开 | 控制台账号登录并回到目标地址。 |
| 开始创作 | `/start` | 登录 | 趋势发现 / 商单 Brief / 自由创作三条路径；账号、赛道与目标配置。 |
| 工作流仪表盘 | `/dashboard/:threadId?` | 登录 | 状态 Hero、总进度、下一步行动、阶段管线、内容卡、评估与优化建议。 |
| 内容审核 | `/review/:threadId?` | 登录 | 待审队列、文案编辑、视觉方案、评估参考、结构化反馈与发布确认；支持严格空态与展开面板。 |
| 数据分析 | `/analytics` | 登录 | 账号范围、时间窗口、指标卡、增长洞察、趋势/互动图表、帖子明细与 CSV 导出。 |
| 质量评估 | `/evaluation` | 登录 | 创作者质量总览、RQGM 趋势、维度诊断与单篇评估明细。 |
| 历史记录 | `/history` | 登录 | 跨账号浏览工作流历史、状态筛选、对话/产物查看；`?tab=free-drafts` 展示自由草稿、表现快照与详情抽屉。 |
| 设置 | `/settings?tab=…` | 登录 | 分栏：`console-users`、`xhs-accounts`、`system-config`、`public-ux-telemetry`、`safety-gates`、`maturity`、`acceptance`。 |
| 帮助中心 | `/help` | 登录 | FAQ、快捷键说明、引导与反馈复制。 |
| 自由创作 TUI | `/tui?mode=free` | 登录 | 终端式创作工作区；独立懒加载，保留命令能力与快捷建议。 |
| 404 | 未匹配路径 | 公开 | Atelier 风格 NotFound 与返回入口。 |

路由使用异步分包；自由创作 TUI 只在用户选择自由创作或明确操作时预取，空闲预取仅预热开始创作页，避免登录后首屏加载 xterm/WebGL 依赖。

## Atelier 设计系统

核心实现在 `src/styles/atelier.css`，完整约定见 `.trellis/spec/frontend/component-patterns.md`。

### Token 与语义色

- **画布**：海盐瓷白 `#f5f7f4`（亮色）/ 通透海军蓝 `#132b3a`（暗色），带细腻点阵纸纹。
- **墨色与表面**：`--studio-ink`（`#17272f` / `#f5fafb`）、`--studio-surface`（`#fffefc` / `#1a3748`）、`--studio-surface-raised`（`#ffffff` / `#23475c`）、`--studio-surface-soft`（`#f4f8f6` / `#1d3e51`）、`--studio-surface-strong`（`#e4ede9` / `#2b5269`）。暗色海军蓝表面明亮通透：canvas `#132b3a` / deep `#0d2230`、ink-soft `#d7e7ec`、muted `#b6d0da`、faint `#9ab9c6`、lines `rgba(213,236,245,.2)` / strong `.34`；亮色 muted `#5f747c`、faint `#637780`（4.5:1 以上）。
- **编辑舞台与侧栏**：亮色 `--studio-stage: #162c3a`（soft `#223e4f`）；暗色 `--studio-stage: #173143`（soft `#264b60`）。亮色 Hero 与档案主视觉覆写为海盐白底 + 港湾蓝 / 海玻璃 / 蜜光浅渐变；侧栏亮色 `#f4f7f5`（raised `#ffffff`、ink `#17272f`、muted `#4c636d`、faint `#586e77`），暗色侧栏 `#0d222f`（raised `#1d3e52`、ink `#f6fbfd`、muted `#c7dce6`、faint `#98b6c3`）。主强调色是港湾蓝 `#1d6a8a` / `#79d0ea`，松石 `#247a6d` / `#76d9c3`、蜂蜜金 `#a66f1f` / `#f1c56f`；旧 `plum` 变量只作为少量暖陶土 `#ad5b4e` / `#f09e8f` 辅助，ocean `#155e75` / `#8ddcf3` 与蓝同源。填充主按钮 `#1b6482` / `#1f7896`，白字对比 6.58 / 5.17:1；亮色正文 14.25–15.23:1、弱化 4.87:1，暗色正文 13.91:1、弱化 / 表面 7.73:1。
- **语义色**：朱砂红 `#df463d` / `#f57b6f`、松石绿 `#167d70` / `#7bd5c4`、琥珀 `#b47b24` / `#efc370`、梅紫 `#826398` / `#c9a7e3`（依次为亮色 / 暗色；主行动、完成与数据、提示与修订、图表与辅助区分）。填充主按钮使用 `--studio-accent-fill`（`#cb4339` / `#cf3d34`）确保白字达到 AA。
- **字体**：标题与关键数字使用 `--studio-font-display`（Noto Serif SC / 宋体回退栈），正文与控件使用 `--studio-font-sans`（Inter / Noto Sans SC / 系统中文无衬线）。

### 可复用原语

- 容器：`.studio-card`、`.studio-card-soft`、`.studio-card-stage`（墨色舞台）、`.studio-card-hover`、`.studio-chip (-accent / -pine / -gold)`。
- 控件：`.studio-btn (-primary / -pine / -gold / -ink / -line / -quiet / -stage-line / -sm / -lg)`、`.studio-field`。
- 排版：`.studio-eyebrow`、`.studio-display`、`.studio-section-title`、`.studio-label`、`.studio-lead`、`.studio-num`、`.studio-rule`。
- 页头由 `PageHeader.vue` 输出 `.studio-page-header`；公开页展示/回放复用 `PublicReplayResult.vue` 的纸面结果排版。

### 兼容与暗色策略

- `tailwind.config.js` 把 Tailwind 常用色阶（`slate/gray/stone/zinc/neutral`、`rose/red/pink`、`violet/purple/indigo`、`teal/cyan/emerald/green/sky/blue`、`amber/orange/yellow`）及 `white/black` 统一映射到 Atelier 珠光/茄墨色系；新组件优先直接使用 `.studio-*` 与 `--studio-*`。
- 旧 `liquid-glass*` / `backdrop-blur-*` 被纸面不透明表面与全局中和规则替代，不恢复大面积磨砂玻璃。
- `main.css` 的历史暗色重映射层已把旧的冷色 slate/teal/violet/rose 字面量替换为 Atelier 暖色对应值；新组件仍应写显式 `dark:` 变体或 Token，不要向兼容层新增规则。需要避开历史重映射的元素使用 `dark-explicit`。
- 审核展开区的只读提示使用独立的 Atelier 表面（如 `.review-plan-card`、`.review-intent-chip`、琥珀修订建议卡），事实链、冲突证据等子组件全部有暖色暗态。

## 动效系统

动效是 Atelier 表达的一部分，但只允许**低开销的合成层属性**。

- **入场**：展示页 Hero 标题按行上浮、正文/按钮/案例卡错开出现；开始创作 Hero 逐项入场；路由切换为柔和上浮淡入（`PageTransition`，默认 200ms）。
- **主题切换**：公开 Showcase 与登录后开始创作页只提供暗色 / 亮色两态（`ThemeToggle binary`），默认暗色；`ensureHomeTheme()` 会把未解析的 `system` 偏好提升为明确的暗色并持久化，`index.html` 首屏前脚本提前应用以免闪烁。其他页面保留三态循环。
- **环境光与状态**：展示页光晕漂移、案例底板悬浮、标签扩散环；开始创作光晕与“准备就绪”扩散环；仪表盘光晕、状态环与进度条扫光；运行中的流程节点扩散环。
- **指针跟随柔光**：`v-pointer-glow` 在公开 Showcase、开始创作与工作流仪表盘的 Hero 内驱动一层预绘制多色径向柔光（`.pointer-glow-layer`）。细指针进入时渐显，移动时以 rAF 节流写入相对中心的 `--pgx/--pgy`，只通过 `translate3d` 平移合成层；离开 Hero 渐隐。Dashboard 的光层透明度略低，保持标题与进度条清晰。粗指针、触屏与 `prefers-reduced-motion` 不安装监听器，不产生额外动画；键盘操作路径不受影响。
- **工作区页头色调光晕**：`PageHeader` 将 `--page-tone` 与 `--page-tone-soft` 内联到 `<header>`，标题各异色同时驱动 26 秒轻幅漂移的页头右上柔光（桃 / 松 / 紫 / 琥珀 / 石灰），使仪表盘以外的工作区页头也有连续而克制的色彩呼吸。`v-motion-pause` 在页头离屏时暂停光晕；`max-width:639px` 与 `prefers-reduced-motion` 下停止动画保留静态色调。Dashboard 主样式 `.dash-hero` 的主光晕改用 `--dash-tone-soft`，并新增 24 秒的青绿 / 梅紫互补柔光（`::after`），两种颜色在卡片左右下角缓慢交叠，离屏与移动端均暂停。
- **特色流程展区 WorkflowTheatre**：`components/showcase/WorkflowTheatre.vue` 用 `role=tablist/tab/tabpanel` 展示趋势洞察、策略规划、共创成稿、人工审核、发布留痕、数据复盘六个阶段；点击或方向键 / Home / End 切换（roving `tabindex`），面板通过 Vue `Transition` 只做 opacity + 位移切换，每阶段展示关键输入、阶段产出与人的决定，并带一种独立的调色（珊瑚 / 琥珀 / 梅紫 / 松石 / 陶橙 / 深青，暗色自适应提亮）。`prefers-reduced-motion` 下过渡关闭；移动端标签自动改为 3×2 排列。
- **三种创作方式展廊 FeatureGallery**：`components/showcase/FeatureGallery.vue` 用三张带触感插画的卡片分别展示趋势发现、商单 Brief、自由创作，纯 CSS 绘制趋势柱 / Brief 勾选单 / Agent 终端，分别带 4.6 秒轻呼吸（transform/opacity）和 1.45 秒光标闪烁；卡片沿用 `v-reveal` 120ms 内错开入场、`v-spotlight` 聚光与 `.studio-card-hover`，根节点 `v-motion-pause` 使离屏时所有插画动画暂停，移动端与减少动态效果直接静态显示。卡片底部 CTA 通过 `goCreate('features')` 进入创作。
- **公开阅读指南**：末尾四条原生 `<details>` 问答（来源 / 回放内容 / 访客权限 / 结果边界），无额外 JS 状态、键盘可直接展开；`+` 开关通过 transform 旋转，减少动态效果关闭过渡。
- **公共路由转场与固定背景**：`PageTransition` 对 `showcase` / `replay` 使用仅 `opacity` 的 `page-fade`，工作区继续 `fade-slide`。原因是带 transform 的 route wrapper 会在进入动画期间成为内部 fixed 背景的包含块，动画类移除时这些装饰层瞬间跳回视口会制造约 0.35 的 CLS；fade-only 保持舞台稳定，扩展后的 Showcase 首次加载 CLS 归零。
- **Atelier Lumen · 环境光与材质增强（2026-12-27 最终）**：除 Start 外的所有非 TUI 页面（Dashboard / Analytics / Review / History / Evaluation / Settings / Help 及 Login / 404）都在 `.liquid-mesh-bg` 内多了一层克制的 `.workspace-atmosphere`：四团 `.workspace-aura-{rose,gold,pine,plum}`（30 / 34 / 37 / 40 秒，位移 ≤1.7rem、scale ≤1.04、opacity 约 .48–.9，浅色 α .22–.24 / 暗色 α .14–.16）只在 fixed 背景上漂移，不进入卡片或文字区域；`max-width:639px` 与 `prefers-reduced-motion` 静态保留 opacity .62 并 `will-change:auto`。`.studio-card` 增加极淡的珊瑚→透明、松石/梅紫→透明双对角釉面；`PageHeader` 新增以 `--page-tone` 渐隐的 2px 底部「色彩索引线」，图标块增加柔和高光；这两项为静态材质而非动画。开始创作的 `.mode-card` 接入 `v-spotlight`（细指针聚光、粗指针/reduced 跳过），Dashboard `.dash-hero` 接入 `v-pointer-glow`。同时把遗留在 PageHeader / MetricCard / 两个 ECharts 图表 / FeatureGallery / WorkflowTheatre / public-pages spotlight 的旧强调色全部同步至珠光茄墨色票（包括卡片渐变、折线与柱状图、选中态、行内边与 spotlight 光色），消除新旧色层混用。收敛后纯净样本：Showcase / 开始创作 / Dashboard / Analytics 均 165.0–165.1 FPS，滚动最大间隔 6.3–7.9 ms，CLS 0 / 0 / 0 / 0.002，无长任务。
- **首页纸感背景与主视觉极光**：公开 Showcase 的固定氛围层以中性象牙/石墨纸底承载四团柔和色彩光场——珊瑚、藏红花、松石青、梅紫（`showcase-aura-*`）——配细点纸纹与很淡的**静态**同心轮廓环。光场以 22 / 25 / 28 / 31 秒周期用 `translate3d`、`opacity` 与不超过 `1.04` 的轻微缩放缓慢游移；点阵层以 `transform: translate3d` 在 28 秒内平移 22px 形成轻微纸粒流动（`showcase-grain-drift`）。主视觉深色舞台内部再有四团同色系内发光（`.hero-stage-glow-{gold,pine,plum}` 加基础珊瑚光，20 / 24 / 27 / 30 秒）缓慢呼吸，使色彩不只在页面边缘可见；`.studio-card` / `.studio-card-stage` 增加极细的顶部内高光，提升纸面与石墨舞台的触感。全部只用合成层属性，没有大范围模糊、背景重绘、旋转放射日芒或旋转图层。移动端与减少动态效果用户保留四色静态层次但停止所有漂移、纸粒与内发光动画。登录后的开始创作页（`app-shell-home`）在 `.liquid-mesh-bg` 内增加同源四色动态光场（22 / 26 / 29 / 32 秒），Hero 内同样四色内发光（20 / 24 / 26 / 29 秒）；其他数据工作区保持安静静态纸纹底。让固定 `z-index:-1` 的 `.liquid-mesh-bg` 可见的做法是把 `#app` 背景设为透明，使氛围层画在 `html/body` 画布之上、内容之下；不要给 `.app-shell` 加 `isolation:isolate`，它会形成新层叠上下文，导致 Teleport 到 body 的遮罩覆盖固定移动底栏。
- **交互反馈**：按钮扫光（`.studio-btn::after`）、卡片悬停抬升并渐显阴影（`.studio-card-hover::after`）、模式卡图标轻抬、侧栏导航位移与激活标记动画、案例卡聚光（`v-spotlight`）。
- **展示页能力条**：桌面端为双副本 `translate3d(-50%)` 无缝 marquee，悬停暂停；移动端与减少动态效果用户使用原生横向滚动。
- **滚动揭示**：`v-reveal` 仅用于首屏以下的营销卡片、方法步骤等次级内容，绝不套在首要结果容器上；入场结束后自动移除 `reveal-base` / `will-change`，不污染后续悬停过渡。
- **离屏暂停**：`v-motion-pause` 在装饰动画离开视口时切换 `.motion-paused` 并暂停 CSS 动画；切换标签页由浏览器节流。
- **减少动态效果**：所有新增 keyframes 均配套 `@media (prefers-reduced-motion: reduce)`；`v-reveal` 直接显示、`v-spotlight` 对粗指针/减少动态效果保持惰性，`AnimatedCounter` 直接跳到最终值。
- **性能红线**：循环与悬停动画只驱动 `transform` / `opacity`；不恢复大面积 blur、`backdrop-filter`、渐变色位移动画、常驻 box-shadow 过渡或 conic border beam。展示页回放的 `border-beam` / `gradient-flow` 保持关闭，审核队列待审圆点保持静态。

- **亮色减暗（2026-12-27 最终）**：用户反馈「亮色模式下，暗部太多了」，因此将亮色的大面积深色逐一改为纸面与彩色浅表面，暗色模式保持原样。亮色根级 `--studio-sidebar*` 切换为珠光纸侧栏（`#fbf5f4` / raised `#fffdfc` / ink `#282127`），Navbar 的白色蒙层、深色硬编码、图标与语言按钮 hover 全部有 `html:not(.dark)` 覆盖；Home Hero、Showcase `.hero-stage` 与 `.featured-side`、Login `.login-stage`、Dashboard `.dash-next` 均使用珠光浅渐变 + 浅色文字/阴影变量，并保留四色光场与 pointer-glow。亮色 `.studio-btn-ink` 从深墨改为梅紫主色；AccountScopeBar 选中账号改珊瑚浅底、StatusFilterBar 选中态改松石浅底、Showcase / Replay 活动筛选改珊瑚浅底；`.studio-card-stage` 深色基 token 只保留给暗色和反白控件，不在亮色形成整块暗区。所有 `html:not(.dark)` 覆盖在暗色下不生效，回归截图确认暗色 Home / Dashboard / Analytics / Review / Settings 等保持茄墨舞台与暗色侧栏。侧栏正文 / 次要 / 弱提示对比度 14.56 / 6.77 / 4.87:1；浅色 Hero 墨色 14.86:1、色墨 6.83:1、次墨 7.63:1；亮色梅紫主按钮白字 5.28:1。

- **暗色去灰（2026-12-27 最终）**：用户反馈「暗色模式下有点灰蒙蒙的感觉，优化」。将暗色从低彩度暖紫灰茄墨升级为更饱和的午夜靛紫：画布 `#1c1930`、deep `#131122`、表面阶梯 `#2e2948` / `#29243f` / `#373050` / `#453d64`；墨色 `#faf4ff`、次级 `#e3d9f4`、弱化 `#c8bde0`、faint `#a498c0`；边框提亮到 `rgba(231,218,255,.18)` / strong `.32`，阴影改为靛蓝黑；舞台 `#2d2848`、侧栏 `#151327` / raised `#2d2749`。五色强调提亮为珊瑚 `#ff8f83`、松石 `#83e3d1`、琥珀 `#f6cc7e`、梅紫 `#d7b1f3`、海青 `#84dff7`；dark workspace/home/showcase aura 与 Hero glows 的彩度、透明度上调，Showcase 暗色底改为靛紫渐变并允许彩色更清晰；暗色 `.studio-card` 釉面与描边更清晰。`main.css` 的 137 个 `html.dark` 重映射块、`tailwind.config.js` warmStone 上层 `800–950` 同步靛紫，修复 `dark-explicit` 表单仍显示暖灰旧底的问题；AccountScopeBar 的暗色 workspace 徽章保持可读。全部色值修改只作用于暗色（亮色 10 页回归与 390px 移动端不变），亮色减暗成果保留。收敛后暗色桌面 19 个路由、移动端 6 个核心页 0 溢出 / 0 脚本错误；Showcase / Start / Dashboard / Analytics 滚动 164.9–165.2 FPS、无长任务。

- **暗色选中态与行动材质（2026-12-27 续作）**：`AccountScopeBar` 亮色默认选中改为珊瑚浅底 + 深朱砂字；暗色不再使用反白 `--studio-ink` 药丸，而是珊瑚柔光底（`--studio-accent-soft`）、`#ffd0c9` 字与 `rgba(255,143,131,.56)` 边框，工作区徽章用松石柔光 / `--studio-pine-ink`，计数在 `rgba(10,6,24,.28)` 小底上保持层级；琥珀选中态保持金调并统一浅字徽章。`StatusFilterBar` 暗色选中改为浅松石底 / 薄荷字 / 松石描边，计数提高至 opacity .82；Showcase `filter-chip-active` 暗色改为珊瑚浅底；Replay 的 `dark:bg-white` 活动视图按钮由 `html.dark` 覆盖为珊瑚浅底 + 浅珊瑚字 + 内描边，不再出现刺眼白块。暗色 `.studio-btn-ink` 从白底深字改为优雅梅紫实色 `#7952a3` + 白字（5.74:1），hover `#8560b0`，配柔和靛蓝阴影；亮色保持 `#7f5b98` 梅紫。实测选中态文字对比 8.4–9.4:1，亮色既有选中样式不变。

- **重新定色 · Harbor & Honey（2026-12-27 最终）**：用户反馈「配色不好看，重新优化」，因此放弃上一轮紫调 / 珊瑚红主导的方案，重整为海岸编辑风：**港湾蓝主色 + 蜂蜜金辅助行动 + 海玻璃松石 + 暖陶土仅告警**，不再让紫、粉、珊瑚、绿同时抢主角。亮色改为海盐瓷白 / 白色纸面、深层港湾蓝主按钮与浅蓝 / 海玻璃 / 蜜光环境，暗色改为明亮的蓝绿海军蓝表面、天蓝主强调与蜂蜜金按钮。`atelier.css`、`tailwind.config.js`、`main.css` 旧映射与所有组件硬编码颜色已系统迁移；恢复 4.5:1 以上辅助文字对比。阴影、点阵、渐变与原有动效 / 响应式 / 双语机制全部保留。

## 性能约定与实测

- **路由预取跟随意图**：`utils/routePrefetch.ts` 空闲时只预热轻量开始创作页；TUI/Dashboard 等在悬停、聚焦、指针按下或实际选择时加载。
- **CLS 防线**：`App.vue` 为异步 Navbar 预留固定宽度 `.app-sidebar-slot`（桌面 272px / 平板 82px），避免首屏内容右推；当前 Home/Dashboard CLS 为 0。
- **异步渲染**：屏幕外卡片、历史行、图表、洞察面板与 `.content-card-surface` 使用 `content-visibility: auto` + `contain-intrinsic-size`；不要给 `.liquid-mesh-bg` 加 `contain`。
- **绘制成本**：卡片悬停阴影用伪元素透明度渐显，按钮扫光用裁剪层平移，聚光使用固定径向渐变精灵 + `translate3d`；不再逐帧重绘大面积阴影或背景。
- **主题切换**：切换期间 `html.theme-switching` 禁用全局过渡；暗色 Token 统一为暖色，减少亮暗切换的视觉跳变。

生产预览实测（2026-12-26，1440×1000 headless Chromium，fixture 数据；下表是迁移到 Blood Browser 之前的历史 Chrome 基线，新样本请在 Blood Browser 上重新建立基线）：

| 页面 | 平均滚动 | 悬停最大帧间隔 | 主题切换（浅→深 / 深→浅） | CLS |
| --- | ---: | ---: | ---: | ---: |
| 公开 Showcase | 165.0 FPS | 18.2 ms | — | 0 |
| 开始创作 | 165.0 FPS | 24.1 ms | 31.0 / 15.2 ms | 0 |
| 工作流仪表盘 | 165.0 FPS | 6.3 ms | 24.3 / 12.2 ms | 0 |
| 历史记录 | 165.1 FPS | 13.4 ms | 17.0 / 12.2 ms | 0.003 |
| 数据分析 | 166.1 FPS | 6.7 ms | 37.4 / 23.4 ms | 0.002 |
| 内容审核（完整展开 fixture） | 121.0 FPS | — | 18.2 / 12.2 ms | 0.003 |

> Headless 指标随宿主负载波动（曾观察到整体掉帧后复测恢复）。做回归判断前应多次采样并对比同机基线；详细结果保存在 `.trellis/tasks/*/research/perf-*.json`。

## 可选配色方案（2026-12-27）

- 配色改为运行时色板：`<html data-palette="harbor|cedar|camellia|nocturne">`，默认 `harbor` 港湾蓝 × 蜂蜜金；另外三套为 **雪松绿 × 杏桃**（林间自然）、**山茶红 × 香槟**（温润东方）、**曜石青 × 薄荷**（克制现代）。每套都完整定义亮色与暗色两套 Token，没有只换单个强调色。
- `stores/theme.ts::PALETTE_PRESETS` 是 UI 的名称、说明、四色预览与 `theme-color` 元数据的唯一来源；`palette` ref 持久化到 `localStorage['xhs-palette']`，切换立即写入 `data-palette` 并沿用 `theme-switching` 首帧保护，`meta theme-color` 按当前明暗取对应值。`index.html` 在首屏前读取并验证同 key，避免闪回默认配色。
- `components/PalettePicker.vue` 在 Showcase / Replay / Login / 404 / 工作区侧栏与移动端「更多」/ AgentTUI 均可用，图标按钮 `aria-haspopup="menu"` / `aria-expanded`；弹出菜单使用 Teleport + fixed 自适应视口，`role=menu`、每个选项 `role=menuitemradio` + `aria-checked`，支持 ↑↓ Home End、Escape 关闭并把焦点还给触发器、点击外部关闭；四格实时色样与中英文名称/描述可见。移动公共页 390px 仍未溢出。
- 组件样式将主导硬编码色转换为语义 CSS 变量与 `--studio-*-rgb`（如 `rgba(var(--studio-accent-rgb), .18)`），因此渐变、光场、描边、悬浮与暗色覆盖会随色板变化。ECharts 的 canvas 不解析 CSS `var()`，`useChartTheme.ts` 提供 `cssColor/cssRgba` 用 `getComputedStyle` 解析变量，并依赖 `themeStore.palette` 重算，TrendChart / EngagementChart 在线切换色板即时重绘。
- 测试：`tests/components/PalettePicker.spec.ts` 验证四项菜单、点击立即应用/持久化/关闭、Escape 还原焦点；`tests/stores/theme.spec.ts` 增加色板持久化、`data-palette`、明暗 `theme-color` 测试。Playwright 验证 4 套 × 明暗 8 个 `/start` 主题、实时选 cedar 后 token 与背景变化、刷新后仍为 cedar、`meta=#102720`；视觉对照见 [四套配色预览](../docs/assets/readme/color-schemes.png)。

## Harbor 图标系统（2026-12-27）

- **品牌标志 Harbor Mark**：新增 `components/BrandMark.vue`，以双帆、潮汐线与蜂蜜金太阳组成自定义矢量标志，替换侧栏、公开 Showcase、登录页、开始创作面板与确认弹窗中原来的通用 Rocket / BookOpen 品牌占位。图形使用 `--studio-canvas` 与 `--studio-gold`，随四套色板与明暗主题自适应。`public/favicon.svg` 同步换为深蓝渐变底 + Harbor Mark，不再使用文字「小」与旧红黄渐变。
- **Harbor Glyphs 图标库**：新增 `components/icons/harborGlyphs.ts`，54 个高频图标改用自绘 24px 网格图标：统一 1.7px 圆头描边、开放转角、灯塔 / 纸页 / 潮汐轮廓和一层低透明度双色墨填色（AlertTriangle、RefreshCw、Sparkles、Rocket、Pencil、Settings、Palette、Search、Upload、Wifi 等）；较少用的工具图标由 `AppIcon` 回退 Lucide，同样使用 1.7px 描边，并补齐 User / Info / Download / ScanText / Link / Settings2 / Image 映射。所有 `size`、`variant`、`animate`、`ariaLabel` 接口保持兼容。
- **验证**：`tests/components/HarborIcons.spec.ts` 验证 54 个自绘图标数量、24px 视图、1.7 描边、无障碍隐藏/命名、Lucide 回退与 BrandMark 结构。核心页亮暗视觉检查 0 溢出 / 0 脚本错误；全量 97 文件 / 892 测试。图标总览见 [Harbor Glyphs](../docs/assets/readme/harbor-icons.png)。

## 多语言覆盖（2026-12-27）

- 所有路由均可切换到简体中文 / English：Showcase 与 Replay 公共导航、Login / 404 右上角悬浮控件、工作区 Navbar / 移动端「更多」、AgentTUI 状态栏。`LanguageSwitcher` 分为完整双按钮分段控件与紧凑单按钮（公开页窄屏、TUI），带 `role="group"` / `aria-pressed`、本地化 `aria-label` / `title` 和 44px 触控目标；TUI / 侧栏使用独立 `onDark` / `sidebar` 调色，不读取亮色页面的白底导致突兀。
- 语言偏好持久化到 `localStorage.language`；`stores/language.ts` 在异步加载 locale 时按点击序号取消过期请求，切换后同步 `<html lang>`。`index.html` 在首屏前按持久化语言设置语言与初始标题；`App.vue` 为所有非 Showcase/Replay 路由按 `ROUTE_TITLE_KEYS` 设置本地化 `document.title`。
- Showcase / Replay 的 SEO `title`、`description`、Open Graph 与 Twitter 元数据由已解析翻译 computed 驱动（监听翻译而非仅 locale，解决英语懒加载后标题停留在中文 fallback）；英语 `seo.title` 用 `·` 分隔，避免 vue-i18n 把 `|` 当复数分隔符而截断品牌。
- 预定义垂类显示通过 `utils/niche.ts` 映射（14 个产品赛道 + 历史别名），仅翻译展示标签，发送后端的规范值仍是中文；`CreatorStatsPanel` 的已知项只显示翻译后的下拉选项，自定义输入仅在未知 / 未选时出现。`utils/localizedBuiltins.ts` 为内置安全门描述、验收门标题 / 负责人 / 催办 / 豁免摘要提供可回退英文；未知后端文本只透传，不误译用户内容。原硬编码 Ripple 降级提示、快捷键面板标题、QR 图片 alt、工作流产出 / 创作栏 aria-label 全部 i18n 化。
- 自动化覆盖：`tests/i18n-coverage.spec.ts` 验证完整 / 紧凑切换、持久化、`html lang`、垂类与内置治理文案；`AcceptanceSignoffPanel` / `SafetyGatesPanel` / `WorkflowCardBody` 等既有断言同步。Playwright 以 `localStorage.language=en` 逐页巡检 19 个路由，确认标题全部英文、可见中文只剩用户内容 / 中文语言按钮 / 账号数据；移动端 390px 无横向溢出。

## QA 与测试

```bash
# 2026-12-27 全量：97 个测试文件 / 892 个测试通过；i18n 2683 keys 一致
npm run test:run
npm run i18n:check
npm run type-check
npm run build
```

`npm run test` 是 watch 模式；CI/验收请使用 `npm run test:run`。仓库当前未提供 E2E npm script。

### 视觉验收（fixture 驱动，不写业务数据）

`visual-qa.mjs` 与 `perf-audit.mjs` 的无头浏览器是 [Blood Browser](https://github.com/context-dot-dev/blood-browser)，`playwright-core` 只作为 CDP 客户端（`chromium.connectOverCDP`），不再启动 Chrome/Chromium。脚本默认自动挑选空闲端口启动 `blood-browser serve --cdp`，结束时停止；已有服务时可用 `BLOOD_BROWSER_CDP_URL=http://127.0.0.1:9222` 直接连接（带 token 时用 `ws://127.0.0.1:9222/?token=...`）。

一次性准备：

- **Linux / macOS**：`npm install` 会安装 `frontend/node_modules/.bin/blood-browser`（也可用官方 `install.sh` 装到 PATH）；需要 Node 20+。
- **Windows**：Blood Browser 0.1.12 的原生 Windows CLI 暂不支持 `serve --cdp`，脚本会自动改用 WSL 里的 Linux 版。先在 WSL 安装一次：`wsl -- bash -lc 'curl -fsSL https://raw.githubusercontent.com/context-dot-dev/blood-browser/main/install.sh | sh'`。多发行版用 `BLOOD_BROWSER_WSL_DISTRO`，非默认路径用 `BLOOD_BROWSER_WSL_BIN`（Unix 可执行文件路径用 `BLOOD_BROWSER_BIN`）。
- **中文字体**：Blood Browser 通过 fontconfig 读取系统字体。`fc-list :lang=zh` 必须有输出（如 `sudo apt-get install fonts-noto-cjk`；WSL 中可把 `/mnt/c/Windows/Fonts` 加入 fontconfig 后重建缓存），否则截图中的中文会是方框。

```bash
node scripts/visual-qa.mjs --base http://127.0.0.1:4174 \
  --pages showcase,home,dashboard,review,settingsTelemetry,settingsAcceptance \
  --themes light,dark --viewport desktop --tag local
```

- 内置账号/工作流/评估/设置/审核展开/自由草稿等 fixtures；外部请求会被阻断，仅生成截图与报告到任务 `research/` 目录。
- 覆盖：公开页亮暗/移动端、完整设置七分栏（系统配置、公开页监控、安全门禁、成熟度、验收）、带完整文案/视觉/评估的审核展开态、自由草稿抽屉、弹窗与更多菜单。

### 性能审计

```bash
node scripts/perf-audit.mjs --base http://127.0.0.1:4174 --tag local \
  --pages showcase,home,dashboard,history,analytics,review
```

记录 CLS、首屏 long tasks、滚动帧率/帧间隔分布、CDP 主线程 task/style/layout 耗时、悬停帧间隔、点击到下一帧与主题切换耗时。动效或页面结构改动后，请在生产预览上运行并与历史样本对照。

> `perf-audit.mjs` 报告中的 `browser` 字段为 `blood-browser`。Blood Browser 使用自研渲染与 JS 引擎，帧率与 CDP 指标不能和 2026-12-26 的 headless Chromium 历史样本直接比较，请以同引擎样本做回归判断。

## 与后端/部署协作

- 前端通过 `src/api/client.ts` 调用同源 `/api`（开发期由 Vite 代理），类型定义与后端 OpenAPI 对齐；可从仓库根运行 `./scripts/generate_types.sh` 同步生成类型（如 `types/review.ts`、`types/workflow.ts`）。
- 生产由 Nginx 直接提供 `frontend/dist` 静态资源，`/api` 反向代理到后端。`scripts/deploy.sh deploy` 在仅前端变更时会重新构建前端，但**不会重建后端镜像，也不会重启 `xhs-growth` / `ripple-service`**——`dist` 是只读 bind mount，前端发布零中断。
- 该“仅前端跳过重启”的行为同时避免了一个网络陷阱：先重启 `xhs-growth` 再重启 `ripple-service` 会让后端容器保留旧 Ripple IP 的 `--add-host` 记录，导致 `ripple_cas` 不可达。只有后端代码变化触发镜像重建时，脚本才按顺序停止并重建服务容器。

## 相关文档

- [项目根 README（中文）](../README.zh-CN.md) / [English](../README.md)
- [前端组件与性能规范（Atelier、动效、设置与审核约定）](../.trellis/spec/frontend/component-patterns.md)
- [前端交互体验说明](../docs/frontend-ux-optimization.md)
- [部署指南](../docs/deployment.md)
- [API 参考](../docs/api-reference.md)
