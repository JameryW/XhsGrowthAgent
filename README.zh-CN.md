# 小红书增长引擎

面向小红书（Xiaohongshu / RedNote）的 AI 内容运营工作台，按 Kernel-centric 多智能体运行时构建，并在发布前保留人工审核边界。LangGraph 只负责执行任务图；状态、上下文、工具、调度和决策等系统职责由其下方的确定性内核层承担。

[English](./README.md) | [简体中文](./README.zh-CN.md)

[![在线展示](https://img.shields.io/badge/在线展示-df463d)](https://xhs.jameryw.dev/)
[![License](https://img.shields.io/badge/license-MIT-22c55e)](./LICENSE)

> 从趋势发现到可审核、可发布的笔记产出，让证据、决策和中间结果都保持可见。

## 项目定位

小红书增长引擎把增长目标或创作 Brief 转化为可重复执行的内容工作流，将调研、定位、文案、视觉、质量检查、发布、数据分析和互动连接在一次可恢复的运行中，而不是分散在多个提示词和工具里。

适合需要以下能力的创作者、运营人员和团队：

- 将热点或 Brief 转化为清晰的选题角度；
- 产出完整笔记包：标题、正文、标签和视觉方向；
- 在任何内容发布前保留人工确认；
- 按账号查看历史工作流和表现；
- 通过 Web UI、CLI、API 或终端扩展使用同一套工作流。

## 在线产品展示

线上部署提供两个无需登录即可查看的只读页面：

- [打开公开案例展示](https://xhs.jameryw.dev/)：浏览已授权的案例和最终产出。
- [打开示例工作流回放](https://xhs.jameryw.dev/replay/case_c35a6559d23fd17cd832?from=%2F)：按步骤查看从趋势发现到内容审核的证据链。

“开始创作”会进入需要登录的工作区。公开页面用于了解产品和示例结果；创建、运行、审核或发布自己的工作流需要登录并配置凭据。

公开案例展示、工作流回放与登录后的工作区共用 **Atelier（珠光纸 × 茄墨工作室）** 视觉系统：亮色采用清透海盐白纸面、干净的港湾蓝主操作与柔和的蓝 / 海玻璃青 / 蜂蜜金光晕，暗色采用清晰的海军蓝表面、天蓝高光与蜂蜜金辅助操作；配细腻墨色文字与衬线展示标题，暖陶土色只用于提醒与告警。公开首页在卡片下方叠入四团柔和流动色彩（珊瑚、藏红花、松石青、梅紫）、缓慢移动的细点纸粒与很淡的静态同心轮廓环；登录后的开始创作页也拥有同源四色氛围漂移。界面在每一条路由上均可切换简体中文 / English，包括公开页与终端工作区。品牌标志与全站图标已重新设计：双帆 + 潮汐线 + 蜂蜜金太阳的 Harbor Mark 取代原来的通用火箭 / 书本占位（含 favicon），54 个高频 Harbor Glyphs 采用统一的 24px 网格、1.7px 圆头描边与轻双色墨。首页、公共页与工作区工具区均新增调色板按钮，可即时切换四套完整方案：港湾蓝 · 蜂蜜金（默认）、雪松绿 · 杏桃、山茶红 · 香槟、曜石青 · 薄荷；每套都提供亮暗两态并按设备保存。动效仍是这套语言的一部分——标题逐行入场、克制的环境光漂移、能力条无缝滚动、按钮扫光、卡片悬停抬升与指针聚光——全部通过 `transform` / `opacity` 合成层实现，装饰循环离开视口自动暂停，并在 `prefers-reduced-motion` 下完整降级。视觉 Token、多语言覆盖、动效规范与实测性能见[前端说明](./frontend/README.md)。

### 产品导览总览

<p align="center">
  <img src="docs/assets/readme/product-tour-overview.png" alt="四宫格小红书增长引擎产品导览，覆盖公开案例、工作流回放、开始创作和数据分析" width="100%">
</p>

| 区域 | 线上入口 | 访问要求 | 展示内容 |
| --- | --- | --- | --- |
| 公开案例展示 | [`/`](https://xhs.jameryw.dev/) | 无需登录 | 体验六阶段可交互流程展区、三种创作方式插画与公开阅读指南，并浏览已授权案例与最终产出。 |
| 工作流回放 | [`/replay/:caseId`](https://xhs.jameryw.dev/replay/case_c35a6559d23fd17cd832?from=%2F) | 无需登录 | 按步骤查看从趋势发现到内容审核的证据链。 |
| 开始创作 | `/start` | 需要登录 | 选择创作路径、账号和目标，再进入对应工作区。 |
| 数据分析 | `/analytics` | 需要登录 | 切换账号范围、筛选时间窗口并查看增长洞察。 |

先看总览图，再通过下面的功能区块了解各个页面。每张图片都保留完整界面区域并标出清晰边界，打开 README 时可以直接读懂。

### 案例展示首页

<p align="center">
  <img src="docs/assets/readme/live-home.png" alt="带完整边界的小红书增长引擎公开案例展示主视觉区块" width="100%">
</p>

*截图于 2026-12-27 的线上公开部署，展示默认暗色主题。首页只提供暗色 / 亮色两态切换（没有“跟随系统”）；衬线主视觉与珠光纸面案例档案叠在分层茄墨氛围之上，顶部可直接切换中文 / English，能力条在悬停或离开视口时暂停。*

主视觉下方，展示页本身就是一场产品导览：

1. **可交互流程展区** — 六个标签（趋势洞察、策略规划、共创成稿、人工审核、发布留痕、数据复盘）逐步展示每个阶段的关键输入、阶段产出与人的决定；支持点击及方向键 / Home / End，每个阶段有自己的强调色。
2. **三种创作方式插画展廊** — 趋势发现、商单 Brief、自由创作各配一幅纯 CSS 绘制的小插画（轻微呼吸的趋势柱、逐项勾选的 Brief 清单、闪烁光标的 Agent 终端），并用标签说明该路径能带来什么。
3. **公开阅读指南** — 四条可展开问答说明公开案例的来源、过程回放能看到什么、访客无需登录能体验哪些内容，以及为什么案例不代表普遍效果。

首页保留暗 / 亮两态切换，新增内容全部提供中英文文案；桌面端导航新增「特色展示」「精选案例」快捷跳转。

<p align="center">
  <img src="docs/assets/readme/showcase-workflow-tour.png" alt="线上展示页的六阶段可交互流程图展区" width="100%">
</p>

*线上展示页：六个阶段标签、各自强调色、键盘支持与「关键输入 / 阶段产出 / 人的决定」信息卡。*

<p align="center">
  <img src="docs/assets/readme/showcase-feature-gallery.png" alt="线上展示页的三种创作方式插画展廊" width="100%">
</p>

*线上展示页：趋势发现、商单 Brief 与自由创作三张特色展卡，配纯 CSS 小插画与呼吸 / 输入光标微动效。*

![四套可选配色方案 · 亮暗对照](./docs/assets/readme/color-schemes.png)

![Harbor Glyphs 自绘图标库与双帆品牌标志](./docs/assets/readme/harbor-icons.png)

### 工作流回放

<p align="center">
  <img src="docs/assets/readme/live-replay.png" alt="带完整边界的小红书增长引擎工作流回放介绍区块" width="100%">
</p>

*截图于 2026-12-27 的线上公开部署，展示暗色主题。回放在同一套珠光纸 / 茄墨视觉中保留关键决策和生成结果，顶部同时提供语言与主题控件。*

线上公开案例当前展示了：

1. 趋势发现与受众洞察；
2. 策略规划与选题定位；
3. 内容创作，包括标题、长正文和视觉方向；
4. 内容审核，包括关键要点、标签、图片数量和配色方案。

### 登录后工作区功能区块截图

登录后的工作区在公开案例查看器之上增加了按账号隔离的创作与增长运营能力。以下工作区截图于 2026-12-27 使用确定性的本地 QA fixtures 采集，并从首页默认暗色主题开始：账号名称、指标数值、帖子与草稿均为虚构样例，不包含任何真实工作区数据。每张图片都展示当前 Atelier 界面中的完整区域。

<p align="center">
  <img src="docs/assets/readme/authenticated-create.png" alt="带完整边界的已脱敏登录后开始创作区块，展示三种创作模式和快速入口" width="100%">
</p>

*开始创作：选择趋势发现、商单 Brief 或自由创作。选择自由创作后，会先出现目标填写区，再进入 Agent 工作区。*

<p align="center">
  <img src="docs/assets/readme/authenticated-analytics.png" alt="带完整边界的已脱敏登录后数据分析区块，展示账号范围、时间筛选、指标卡和增长洞察" width="100%">
</p>

*数据分析：切换账号范围、选择时间窗口、查看指标卡和增长洞察，并继续查看话题、图表、帖子明细和 CSV 导出。*

### 自由创作路径

自由创作现在会先完成一次清晰的引导，再进入对话工作区：

1. 在“开始创作”中选择目标小红书账号；
2. 输入创作目标、粗略想法或已有草稿，也可以直接套用示例提示；
3. 进入自由创作工作区后，目标会预填到可编辑输入框中，用户确认发送前不会触发智能体；
4. 继续通过对话、`/drafts`、`/evaluate`、`/analytics`、修改和发布完成按账号隔离的创作闭环。

目标和账号会一起带入工作区，因此自由模式生成的草稿和后续洞察会归属于用户刚刚选择的创作者账号。

发布后，`/analytics <id>` 会把互动快照保存到草稿上，最新浏览/点赞/收藏在 `/draft <id>` 和历史页的“自由草稿”标签页中随时可见，无需重新从小红书拉取。多次采集会形成最近 10 次的趋势序列；草稿详情与历史徽标都会显示浏览量较上次的变化。

### 登录后工作区导览

登录后，工作区按账号隔离，覆盖创作、审核、数据分析和账号运营：

| 页面 | 可以做什么 |
| --- | --- |
| 开始创作 | 选择趋势发现、商单 Brief 或自由创作；选择账号；自由创作还会把可编辑目标带入 Agent 工作区。 |
| 工作流仪表盘 | 跟踪实时工作流、查看阶段输出、恢复下一步行动，并继续中断运行。 |
| 内容审核 | 对比生成的笔记包，提交通过/拒绝/修改意见，并明确保留发布边界。 |
| 数据分析 | 切换账号，选择近 24 小时/7 天/30 天，查看指标卡、增长洞察、热门话题、图表、帖子明细和 CSV 导出。 |
| 质量评估 | 查看发布后表现、RQGM 内容评审趋势、样本可信度、质量维度和已评估工作流。 |
| 工作流历史 | 按账号浏览历史工作流，在账号间切换而不改变当前工作区，并恢复或回放历史运行。 |
| 设置 | 管理管控台用户、小红书账号、扫码/浏览器登录态、创作者中心数据绑定、模型/Ripple/向量配置和公开页体验监控。 |
| 帮助中心 | 查看 FAQ、打开键盘快捷键并提交产品反馈。 |

以上能力清单已于 2026-12-26 按当前路由与 fixture 驱动的视觉验收重新核对。账号名称、真实指标、帖子文本和工作流记录会随部署变化，因此不会提交到仓库；仓库中的公开 Showcase / Replay 图片来自线上真实页面，工作区截图使用本地 fixtures 作为可分享证据。

### 从输入到产出

启用相应集成后，一次运行会沿着以下路径，从输入经过工作区步骤，留下可检查的产出：

| 输入或信号 | 工作区步骤 | 可以检查的产出 |
| --- | --- | --- |
| 自由创作目标 | 开始创作 → Agent 工作区 | 可编辑输入框、选中账号和明确的发送决策 |
| 热点或增长 Brief | 开始创作 | 账号、主题、垂类和启动就绪状态 |
| 调研信号 | 趋势侦察 + 内容策略 | 证据、受众洞察、定位和发布时间判断 |
| 创作方向 | 文案创作 + 视觉设计 | 标题、正文、标签、CTA 和视觉方案 |
| 人工决策 | 内容审核 | 发布前的通过、拒绝或修改意见 |
| 已通过的笔记包 | 质量评估 + 内容发布 | 质量结果、发布请求，以及可选的实验/定时发布扩展点 |
| 发布后反馈 | 数据分析 + 用户互动 | 指标、话题模式、帖子明细和下一轮创作信号 |

## 产品能力

| 能力 | 作用 | 主要入口 |
| --- | --- | --- |
| 趋势侦察 | 发现热点、关键词、受众信号和竞品内容模式。 | Trend Scout、公开回放 |
| 内容策略 | 将热点或 Brief 转化为选题角度、受众、时机和增长假设。 | Content Strategist、Dashboard |
| 文案创作 | 生成标题、正文、标签、CTA 和修订版本。 | Copywriter、Review |
| 视觉设计 | 根据小红书内容模式推荐封面概念、布局、配色、风格和图片提示词。 | Visual Designer、Review |
| 人工审核 | 在审核门暂停，由人工通过、拒绝或提出修改意见。 | Review 工作台 |
| 质量评估 | 人工通过后增加 AI 质量检查，将不合格草稿路由回修订流程。 | Evaluation、工作流图 |
| 内容发布 | 对接小红书发布器，并提供 A/B 版本和定时发布扩展点。 | Publisher 工具、API |
| 数据分析 | 读取表现、成本、互动和内容模式，为下一轮创作提供依据。 | Analytics、Analyst |
| 用户互动 | 通过选定账号会话支持评论回复和私信流程。 | Engagement 工具 |
| 账号运营 | 将账号上下文、浏览器会话和历史记录隔离到对应创作者账号。 | Settings、账号控制 |
| Creator Agent 决策核心 | 将创作者身份、判断政策和证据转为可复现的个性化决策，并沉淀关系记忆与待审核学习信号。 | `/api/creator-agent`、[设计说明](docs/creator-agent.md) |
| 长期记忆 | 可选的 hy-memory 记忆引擎，跨会话召回账号画像（chat 场景）与运营经验（working 场景），并由 Analyst 尽力回写；lite（纯向量）/ pro（LLM 抽取）双模式，默认关闭，故障时绝不拖垮主链路。 | Analyst、Content Strategist、[集成说明](docs/hy-memory.md) |

### 端到端流程

```text
热点 / Brief
    ↓
趋势侦察 → 内容策略 → 文案创作 + 视觉设计
                         ↓
                    人工审核门
                         ↓
                    AI 质量评估
                    ↙          ↘
                 修订          发布
                               ↓
                       数据分析 + 用户互动
```

工作流支持恢复，并会暴露状态、中间结果、审核决策和性能日志。审核门是明确的产品边界：智能体可以准备和评估内容，但发布动作仍然可见、可控。发布会先经过确定性策略引擎和人工确认，再由 Tool Gateway 执行，每次执行都会返回不可变回执。

**合规默认偏安全：** 已删除伪造 HTTP 签名（改为明确的 `signature_unavailable`，不静默空结果）；防检测伪装（stealth / webdriver 隐藏）已硬删除；能否发布由确定性失败模式判定器 + 审计（`publish_eligibility`）决定，不交给 LLM 自评；`AUTO_APPROVE_LOW_RISK` 与 `auto_publish` 不可同时开启；私信默认仅回复入站白名单并有日配额；LLM 评估前先做确定性违禁词扫描；商单 brief 发布前须勾选披露确认。详见 [docs/security.md](./docs/security.md)。

## Web 工作区

Vue 3 前端围绕创作、审核、增长和账号运营组织：

| 页面 | 路径 | 作用 |
| --- | --- | --- |
| 公开案例展示 | `/` | 无需登录查看公开案例和最终产出。 |
| 公开工作流回放 | `/replay/:caseId` | 回放公开案例的关键决策和证据。 |
| 开始创作 | `/start` | 选择趋势发现、商单 Brief 或自由创作，配置账号/主题/垂类，或把自由创作目标带入 Agent 工作区。需要登录。 |
| 工作台 | `/dashboard/:threadId?` | 查看实时状态、进度、阶段输出、恢复信息和下一步行动。 |
| 内容审核 | `/review/:threadId?` | 发布前预览、通过、拒绝或修改内容。 |
| 数据分析 | `/analytics` | 查看账号指标、时间范围、增长洞察、热门话题、图表、帖子明细和 CSV 导出。 |
| 质量评估 | `/evaluation` | 查看发布后表现、RQGM 评审趋势、样本可信度和工作流质量结果。 |
| 历史记录 | `/history` | 切换账号范围，筛选、查看、恢复和回放历史工作流；`?tab=free-drafts` 查看自由草稿、表现快照与详情抽屉。 |
| 设置 | `/settings?tab=…` | 管理管控台用户、小红书账号/登录态、创作者中心数据、系统配置、公开页体验监控、安全门禁、台账成熟度与只读验收签字看板。 |
| 帮助中心 | `/help` | 查看 FAQ、键盘快捷键、引导和反馈入口。 |
| 自由创作 TUI | `/tui?mode=free` | 使用带草稿和帮助快捷操作的终端式创作工作区。 |

公开案例展示和回放是安全的浏览入口；私有工作区、账号会话、模型密钥和发布操作仍由登录与本地配置保护。

### 前端体验与性能

- **统一的 Atelier 视觉语言**：`frontend/src/styles/atelier.css` 中的 `.studio-card`、`.studio-btn`、`.studio-field`、`.studio-chip`、`.studio-eyebrow` 等原语覆盖公开页、开始创作、仪表盘、审核、历史、数据分析、质量评估、设置与帮助中心。`tailwind.config.js` 把 Tailwind 常用色阶及 `white` / `black` 映射到珠光 / 茄墨色系；`main.css` 的历史暗色重映射层也已全部转换为匹配的对应值，旧子组件不会在暗色模式下露出深蓝或靛紫色块。将 `#app` 背景设为透明后，固定且 `z-index:-1` 的 `.liquid-mesh-bg` 可显示在 `html/body` 画布之上、全部内容之下；不要给 `.app-shell` 加 `isolation`，否则固定移动底栏会被 Teleport 到 body 的遮罩盖住。
- **首页纸感背景**：公开 Showcase 与登录后开始创作页使用珠光粉象牙 / 茄墨纸底，配四团柔和动态色场——珊瑚、藏红花、松石青、梅紫——在 22–32 秒周期内以适度的 `translate3d`、透明度与不超过 `1.04` 的轻微缩放缓慢游移；公开首页另有 28 秒循环的纸粒平移与很淡的**静态**同心轮廓环（无旋转日芒）。深色主视觉舞台内部再叠入四团同色系内发光（珊瑚 + 琥珀 + 松石 + 梅紫，20–30 秒）缓慢呼吸，让色彩贯穿主体面板；卡片增加细窄的顶部内高光以增强纸面与舞台的触感。在细指针桌面端，`v-pointer-glow` 在 Hero 内驱动一层 rAF 节流的合成层多色珠光，柔和跟随光标并在离开时渐隐；触屏、粗指针与减少动态效果用户不安装监听器。只动 `transform` / `opacity`，既增加色彩层次和灵动感，又不再用高浓度棕色水彩；移动端和减少动态效果用户保留四色静态层次但关闭所有漂移与内发光循环。其他工作区在其后增加更克制的四色环境光漂移；页头新增路由色调索引线，Dashboard Hero 和开始创作的创作方式卡片分别在细指针下出现跟随柔光 / 聚光，移动端与减少动态效果保留静态光层。
- **工作区页头氛围**：每个工作区页面的 `PageHeader` 都带有与语义色调对应的柔和页头光晕（桃 / 松 / 紫 / 琥珀 / 石灰），26 秒轻幅漂移；页头离开视口时由 `v-motion-pause` 暂停，移动端与减少动态效果下停用动画但保留静态色调。仪表盘 Hero 主光晕按状态色调使用对应柔和色，并叠加 24 秒的青绿 / 梅紫互补柔光，使数据页面也有克制的色彩呼吸，而不在阅读内容背后增加杂乱图层。
- **首页主题切换**：公开 Showcase（`/`）与登录后开始创作（`/start`）只提供暗色 / 亮色两态，首次访问或仅存有 `system` 偏好时默认暗色；明确选择过浅色或暗色的用户保留其选择。其他页面仍保留「浅色 → 暗黑 → 跟随系统」三态。`index.html` 的早启动脚本在首屏渲染前应用暗色，选择通过 `xhs-theme-mode` 持久化。
- **合成层优先的动效系统**：展示页标题逐行上浮、Hero 文案与案例卡错开入场；环境光漂移、案例底板轻浮、标签与流程节点扩散环；桌面端展示页能力条为双副本无缝 marquee（悬停与离屏暂停，移动端/减少动态效果改为原生横滑）；按钮使用裁剪层扫光，卡片悬停通过伪元素透明度渐显阴影并轻抬，案例卡聚光使用固定径向渐变精灵 + `translate3d`；首屏以下营销卡片与步骤使用一次性 `v-reveal`；仪表盘进度条带流光。
- **动效可访问性**：`v-motion-pause` 在动画宿主离开视口时切换 `.motion-paused` 暂停循环；所有新增 keyframes 均配备 `prefers-reduced-motion: reduce` 降级；`v-reveal` 对减少动态效果用户跳过隐藏态，`v-spotlight` 对粗指针保持惰性，`AnimatedCounter` 直接跳到终值。
- **渲染与加载护栏**：异步 Navbar 先以 `.app-sidebar-slot` 占位（桌面 272px / 平板 82px），开始创作与仪表盘 CLS 为 `0`；路由预取跟随用户意图，TUI 只在选择自由创作或明确操作时预取；屏幕外卡片、历史行、图表、洞察面板与内容卡片启用 `content-visibility: auto`；不使用大面积 `filter: blur()`、`backdrop-filter`、渐变色位移动画或大面积 `box-shadow` 过渡；回放证据面板不放装饰动画。
- **生产预览实测（2026-12-26，1440×1000 headless Chromium，fixture 数据）**：

| 页面 | 平均滚动帧率 | 悬停最大帧间隔 | 主题切换（浅→深 / 深→浅） | CLS |
| --- | ---: | ---: | ---: | ---: |
| 公开 Showcase | 165.0 FPS | 18.2 ms | — | 0 |
| 开始创作 | 165.0 FPS | 24.1 ms | 31.0 / 15.2 ms | 0 |
| 工作流仪表盘 | 165.0 FPS | 6.3 ms | 24.3 / 12.2 ms | 0 |
| 历史记录 | 165.1 FPS | 13.4 ms | 17.0 / 12.2 ms | 0.003 |
| 数据分析 | 166.1 FPS | 6.7 ms | 37.4 / 23.4 ms | 0.002 |
| 内容审核（完整展开 fixture） | 121.0 FPS | — | 18.2 / 12.2 ms | 0.003 |

  Headless 指标会随宿主负载波动，做回归判断前应多次采样对比同机基线；完整方法与复现命令见[前端说明](./frontend/README.md)。

- **前端发布方式**：`scripts/deploy.sh deploy` 在仅前端变更时重新构建 `frontend/dist`，但不重建后端镜像、也不重启 `xhs-growth` / `ripple-service`；Nginx 直接读取 bind mount 的最新静态资源，发布零中断，同时避免重启顺序造成的 Ripple IP 绑定过期问题。

## 技术架构

### 运行时

- **后端：** Python 3.11+、FastAPI、LangGraph、Pydantic、Typer、Uvicorn
- **前端：** Vue 3、Vite、Pinia、Vue Router、Tailwind CSS（Atelier Token + 调色板重映射）、vue-i18n、ECharts、xterm.js
- **持久化：** 开发环境使用 SQLite/内存检查点，生产环境使用 PostgreSQL 和 Redis。工作流遥测写入 `workflow_events` 表，持久调度走执行租约，都不在检查点里。
- **浏览器自动化：** Playwright，支持按账号隔离浏览器/CDP 会话
- **可选预测引擎：** Ripple CAS，通过 HTTP 集成
- **可选长期记忆：** [hy-memory](./docs/hy-memory.md)，默认关闭；跨会话召回账号画像与运营经验，引擎故障时降级为空结果、绝不中断运行。chat 场景事实落向量库，working 场景轨迹落 SDK 独立的 coding store —— `list_memories` 会聚合两个存储的读面（working 条目带 `store: "working"` 标记）。

### 内核分层

LangGraph 只执行任务图，系统职责由其下方的确定性内核层承担：

| 分层 | 位置 | 职责 |
| --- | --- | --- |
| RuntimeState / Artifact / Event 三层 | `backend/state/` | 小而有界的检查点；大正文进 artifact store；遥测进 event store；所有读面收口 hydration |
| Context Compiler | `backend/context/` | recall → rerank → dedup → freshness → token budget → compile；L0–L5 稳定 prompt 分层 |
| Tool Runtime | `backend/tools/runtime/` | Agent 只声明能力；超时、重试、权限、限流、错误与追踪在网关统一收口 |
| Durable Scheduler | `backend/db/execution_leases.py`、`backend/api/routes/_takeover.py` | 租约获取/心跳/提交/过期，重启后安全接管 |
| Decision / Action | `backend/creator_agent/policy.py`、`backend/agents/nodes/publish_gate.py` | PublishIntent → 确定性策略 → 人工确认 → 执行器 → 不可变回执 |

设计说明：[架构约定](./docs/architecture-conventions.md)、[任务图规划](./docs/planning.md)、[上下文编译器基线](./docs/context-compiler-baseline.md)、[工具运行时](./docs/tool-runtime.md)、[执行平面](./docs/execution-plane.md)、[发布动作协议](./docs/publish-action-protocol.md)、[结果学习](./docs/outcome-learning.md)。

### Agent 与工具层

| Agent | 代表性工具 | 产出 |
| --- | --- | --- |
| `trend_scout` | `xhs_trending`、`keyword_monitor`、`competitor_analyzer` | 趋势和受众信号 |
| `content_strategist` | `topic_scorer`、`timing_optimizer`、`ripple_predict` | 角度、时机和定位 |
| `copywriter` | `hashtag_researcher`、`title_generator` | 笔记文案和版本 |
| `visual_designer` | `image_prompt_generator`、`layout_recommender` | 封面和视觉方案 |
| `review_gate` | Human-in-the-loop interrupt | 审核或修改意见 |
| `publisher` | `xhs_publisher`、`ab_test_manager`、`post_scheduler` | 策略门控发布：意图 → 确定性策略 → 人工确认 → 网关执行 + 不可变回执 |
| `analyst` | `analytics_reader`、`pattern_detector`、`report_generator` | 表现洞察 |
| `engagement` | `comment_replier`、`dm_handler` | 账号互动动作 |

### 模型路由

系统按任务类型选择模型，但所有生产模型调用统一经 magpie 网关。当前默认（见 `backend/config/models.py`）全部任务使用 `magpie-deepseek-v4.1-flash`，由 magpie 负责上游模型与故障切换：

| 任务 | 项目默认路由 |
| --- | --- |
| 路由、趋势侦察、策略、文案、视觉规划、分析、发布、用户互动、内容分析、版本生成、简报分析、拍摄计划、质量评估、润色、Mock 生成、爆款匹配 | `magpie-deepseek-v4.1-flash` |

不再保留按任务切换 MiMo/DeepSeek 的能力路由；模型访问统一使用 `MAGPIE_API_KEY` 与 `MAGPIE_BASE_URL`。`routing_overrides` 仅供本地测试/基准脚本显式注入，生产调用不传该参数。

## 安装

```bash
git clone https://github.com/JameryW/XhsGrowthAgent.git
cd XhsGrowthAgent

pip install -e ".[dev,browser]"
playwright install
```

复制环境变量示例，并至少配置一个 LLM 提供商密钥：

```bash
cp .env.example .env
```

### 主要配置

| 变量 | 用途 | 要求 |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | Anthropic 模型 | 至少配置一个模型提供商 |
| `OPENAI_API_KEY` | OpenAI 模型 | 至少配置一个模型提供商 |
| `DEEPSEEK_API_KEY` | DeepSeek 路由和趋势侦察 | 可选，若改用其他路由 |
| `DASHSCOPE_API_KEY` | Alibaba/Qwen 发布路由 | 可选，若改用其他路由 |
| `RIPPLE_BASE_URL` | Ripple CAS 服务地址 | 可选 |
| `RIPPLE_API_TOKEN` | Ripple CAS 令牌 | 可选 |
| `HYMEMORY_ENABLED` | hy-memory 长期记忆引擎 | 可选（默认关闭，见[集成说明](docs/hy-memory.md)） |
| `POSTGRES_URI` | 生产检查点/数据库连接 | 生产环境 |
| `REDIS_URI` | 生产缓存和协同 | 生产环境 |

完整环境变量见 [docs/configuration.md](./docs/configuration.md)，密钥和账号会话安全见 [docs/security.md](./docs/security.md)。

## 快速开始

### 使用 CLI 运行工作流

```bash
# 不调用外部 API，验证工作流
xhs-growth run --dry-run

# 指定账号和起始阶段
xhs-growth run --account-id my_account --phase scouting

# 查看工作流并恢复中断运行
xhs-growth status <thread_id>
xhs-growth resume <thread_id>
```

### 启动 Web/API 服务

```bash
xhs-growth serve --port 8000
```

前端开发：

```bash
cd frontend
npm install
npm run dev

# 生产构建和检查
npm run build
npm run type-check
npm run test:run
npm run i18n:check
```

### Python API

```python
from backend.graph.builder import compile_graph_dev

graph = await compile_graph_dev()
config = {"configurable": {"thread_id": "demo-thread"}}

result = await graph.ainvoke(
    {"phase": "scouting", "account_id": "my_account"},
    config,
)
```

HTTP 接口、请求/响应示例、审核提交、数据分析和健康检查见 [docs/api-reference.md](./docs/api-reference.md)。

## Ripple CAS 集成

项目通过 fork 版本 [JameryW/Ripple](https://github.com/JameryW/Ripple) 获取内容预测信号。该 fork 增加了 provider 抽象、顶层 `provider_insights`、分阶段超时和项目使用的 `job.timed_out` 事件。

支持健康检查与 ping、模拟任务提交/查询、紧凑日志、JSON 输出、报告、事件流和取消操作：

```bash
git clone https://github.com/JameryW/Ripple.git
cd Ripple
podman build -t ripple-service:local -f deploy/docker/Dockerfile .
podman run -d --name ripple-service \
  -p 127.0.0.1:8080:8080 \
  -e RIPPLE_API_TOKEN=your_token \
  localhost/ripple-service:local

RIPPLE_BASE_URL=http://127.0.0.1:8080
RIPPLE_API_TOKEN=your_token
RIPPLE_ENABLED=true
```

## oh-my-pi 扩展

可选的 [oh-my-pi](https://github.com/can1357/oh-my-pi) 扩展可以在终端 Agent 中使用同一套工作流：

```bash
cd backend/omp/extensions/xhsagent-ext
npm install
export XHS_AGENT_API_BASE=http://localhost:8000
```

使用 `/xhs [topic]` 开始创作，使用 `/xhs-review` 审核待处理内容；扩展还提供开始、查询、暂停、恢复、取消、通过和拒绝工具。

## 视觉推荐引擎

视觉层使用数据驱动的推荐引擎：从小红书帖子中提取模式，按场景保存并过期，再依据内容类型、兼容性、热度、配色和趋势分数推荐布局与风格。

支持美食、旅行、穿搭、美妆、生活方式、健身和家居等场景，推荐模型位于 `backend/services/visual_analysis.py`，由视觉设计工作流经 `backend/tools/content/` 调用。

## 2026-11 架构升级

本轮升级把 2026 年小红书算法与社媒智能体论文的公开结论落成可复用、可测试的确定性内核模块；新能力随对应节点或参数默认生效，但保留既有契约（dry-run 仍返回 `mock_published`、评估结果新增字段而非替换、上下文惩罚设 0 可恢复旧的尾部裁剪）。

| 模块 | 位置 | 能力 |
| --- | --- | --- |
| Collect-First 预测 | `backend/tools/analysis/collect_first.py` | 四头 `log(1+y)` 预测（阅读/点赞/收藏/评论）+ 64 维文本表示 + 指数核 Hawkes 拟合与 14 天扩散曲线 + 固定种子配对时间/格式反事实；strategist 按预测收藏降序选主推；≥8 条已发布笔记可拟合账号级 log 空间校准（斜率/截距/R²），只校正先验、不重训特征权重 |
| 搜索质量门 | `backend/services/quality_gate.py` | SearchLLM 式 Layer I Soft-AND 底线门（合规/文案/商单语气）+ `geo_readiness` 搜索 GEO 就绪度；评估器输出 `quality_gate` 与 `search_geo` |
| 去 AI 味 | `backend/tools/content/plad.py`、`backend/tools/content/novelty.py` | 31 项 PLAD 心理语言学特征与结构化约束；0.82 余弦阈值的账号历史新颖度惩罚 |
| 记忆效用门 | `backend/memory/hy/promotion.py` | Outcome-Verified Epistemic Gate：收藏率或阅读量达到近 10 篇中位数 1.2×、或人工批准，才晋升 `verified_pattern`；否则记入 `negative_pitfalls` |
| 上下文预算 | `backend/context/compiler.py` | Token 重叠率与边际效用惩罚（`XHS_CONTEXT_OVERLAP_PENALTY`，默认 0.15，设 0 恢复旧的尾部裁剪） |
| 优雅排水 | `backend/db/execution_leases.py`、`backend/api/app.py` | `SIGTERM` 时停止获取新租约、限时等待在途任务、释放本实例全部租约；启动时对 UNKNOWN 发布做读回核实，避免重复发布 |
| 视觉时间衰减 | `backend/services/visual_analysis.py` | 14 天半衰期指数衰减权重（`2 ** (-Δt/14)`），近期封面/版面优先 |
| Dry-run 状态仿真 | `backend/services/context_tree_sim.py` | MCP-Persona 式 `User → Account → Draft/Post → Comment/DM` 有状态仿真，覆盖标题/正文长度、违禁词、会话、签名、频控与私信配额；已发布笔记可追加 `AnalyticsSnapshot` 互动快照 |

### 第 2 期：深水区契约

| 模块 | 位置 | 能力 |
| --- | --- | --- |
| 外部内容护栏 | `backend/tools/runtime/untrusted.py`、`gateway.py` | 趋势/关键词/竞品/搜索/选题工具标记 `external_content=True`；结果清洗零宽字符与“忽略指令/自动批准/改价”等提示注入，`ToolResult.untrusted` 透传给 Agent |
| 结果学习门禁 | `backend/services/outcome_learning.py`、`creator_stats/analyze.py` | 少于 48 小时的笔记不计入；按最近 10 篇成熟笔记的收藏中位数计算年龄校准优势，成熟笔记≥3 且平均优势>0 才可生成晋升信号，并附 Spearman 秩相关工具 |
| Judge 身份与校准 | `backend/agents/evaluator.py`、`backend/services/judge_panel.py`、`judge_calibration.py` | 每条 RQGM 结果记录 `judge_model_id`；按模型最近 50 次评分做均值/标准差标准化，避免限流切换造成趋势跳变；设置 `XHS_HETEROGENEOUS_JUDGE=1` 后同一 magpie 网关用严格/受众/商业三种评审视角并行评分，按维度加权聚合，并把 `judge_panel`（agreement/dissent/votes）写入结果 |
| 前缀缓存断点 | `backend/context/models.py` | `cache_prefix`/`cache_tail`/`cache_prefix_token_cost` 与可选的 `render_with_cache_breakpoint()`；L0–L2 保持稳定，`render()` 字节不变 |
| 私信资格门 | `backend/services/dm_qualification.py`、`xhs_engagement.py` | 五槽位 FSM（日期/租期/车型/预算/区域）+ 外链/联系方式/未核实报价/越权承诺拦截；`dm_handler` 可选 `qualification_state` 与 `known_prices`，不通过时不写效果账本 |
| 周复盘 Bandit | `backend/services/experiment_bandit.py`、`tools/xhs/publisher.py` | 滑动窗口 UCB + Wilson 下界、Canary 变体；`ab_test_manager` 返回 `bandit`/`canary` 与序列式 `sequence` 决策（每个变体先探索到最小曝光，再进入 exploit），仍由人工确认晋升 |

这些模块是工程近似：结果学习使用确定性中位数门槛而非完整因果模型；Bandit 只做离线排序，不自动改线上流量；私信 FSM 的槽位抽取基于正则，不替代人工确认。

### 第 3–6 期：前沿契约

| 模块 | 位置 | 能力 |
| --- | --- | --- |
| 发布前多模态门（13–18） | `backend/services/content_launch.py` | 图文互补/缩略图可读性/垂类美学协同评分（`visual_designer` 已接）；TagLLM 三层 5–8 标签（`copywriter` 已接）；review 风险信号条（evaluator 已接）；Playwright/CDP 会话三态熔断（`xhs.publisher` 已接）；根因分类与单篇 Token 成本（`_runner` 已接）；SSE 统一 `sse_event_frame` |
| 时间与执行（19–24） | `backend/services/temporal_contracts.py`、`backend/db/draft_analytics.py` | 草稿 CAS 版本与独立追加的 `DraftAnalyticsSnapshot`（free API 已接）；24h/7d 正余弦编码与 48 槽位（topic_scorer 输出 `time_pop`，strategist 将推荐时段写入 `content_plan.recommended_posting_slot(s)`）；自抑制 Hawkes 核（topic_scorer 的 `inhibition` 已接）；`compile_jit_subgraph` 模式计划 + `build_jit_graph(mode)`/`compile_graph_dev(mode)` 真实 mode-specific 子图（CLI `--jit-mode`）；商单 Brief 契约字段校验；A/B/C 叙事锚点；Ripple 超时 partial 抢救 + 可选本地回归兜底 |
| 评估与生成（25–30） | `backend/services/evaluation_contracts.py` | 单网关策略（全部任务统一走 `magpie-deepseek-v4.1-flash`，不保留 MiMo/DeepSeek 能力分流）；GRS/GAR 组内相对评审（多版本评估输出 `groupwise`，version_generator 另按质量/文案密度/视觉完备度输出 `version_groupwise` 与 `groupwise_rank`）；PTGS 温度（copywriter 在有评估结果时按 s_max/PLAD 绑定 `temperature`，prompted 路由生效）；APMD 锚点重置与香农熵（creator_stats 持久化 anchor 并输出 `policy_reset`）；PORT 片段级人工修订学习（审核页显式 `edited_title`/`edited_body` → 按字段区分旧/新片段，审核提交即应用人工版本，≥2 次确认后由 copywriter 分字段复用）；真实渲染封面安全区/对比度/缩略图检查（publisher 已接）；SWA 冻结前缀 + ≤160 token 尾部锚点（copywriter 已接） |
| 分发与回放（31–36） | `backend/services/distribution_contracts.py` | EGMF 曝光/限流诊断与可信度（creator_stats 已接）；trend/brief/free 场景权重（evaluator 输出 `scenario_scores`）；多图滑动留存弧与 AVTP Token 分配（`visual_designer` 已接，`image_prompts` 按留存弧重写并写回 `avtp_token_budget`）；粉赞比 BreakoutLift；FanRelationStore 原子 JSON 持久化（DM 成功后写入画像并返回破冰文案）；`/replay` 确定性脱敏 bundle（public API 已接） |

上述模块已完成低风险生产接线（表中标注“已接”）；`compile_jit_subgraph` 仍是带图节点校验的模式计划，`build_jit_graph(mode)` 则按 `export_plan(mode)` 的节点/边生成真正可编译的独立子图；PTGS 已由 copywriter 在提示词约束路径上绑定，但 native structured 路由仍使用模型默认温度；APMD 已由 creator_stats 持久化 anchor 并输出重置决定，到期后会生成 `strategy_reset` 创意建议；PORT 只在审核请求显式提交 `edited_title`/`edited_body` 时学习片段，并按字段分别应用；AI 自动改写不会被当作人工修订；SAIM 场景权重由 evaluator 输出，默认不改变发布决策；设置 `XHS_SAIM_ENFORCEMENT=1` 后，当前模式场景分低于 0.55 且原判定为 approved 时会降级为 needs_revision。模型路由不保留能力分流：所有任务统一走 magpie，发布资格契约未被改动。

两项边界是刻意保留的，而不是未完成项：其一，生产 API 默认仍编译完整图，运行期模式差异由 LangGraph 条件边处理；`--jit-mode`/`compile_graph_dev(mode)` 是显式选择独立子图的入口，独立子图只保留计划内节点，供批处理/调试按需使用。其二，仓库策略是所有 LLM 出网统一经 magpie（见 `CLAUDE.md`），生产路由不按任务切换厂商，全部使用 `magpie-deepseek-v4.1-flash`。

### 第 7–9 期：前沿契约

| 模块 | 位置 | 能力 |
| --- | --- | --- |
| 可见性与分发（37–42） | `backend/services/visibility_contracts.py` | GEO-CiteScore 与 OneSearch 五级语义 ID（`geo_cite_score`/`build_semantic_id_path`/`semantic_id_coverage`）；多账号 72h 矩阵指纹防碰撞（`detect_cross_account_collisions`）；`account_binding_payload`/`assert_account_binding` 账号绑定断言；`build_shooting_plan` 三段式实况 Hook 与 `plan_long_article` 长文发布计划；`plan_storage_tier` 热/温/冷三级存储生命周期；50-Case `DEFAULT_GOLDEN_CASES` 与 `GOLDEN_GATES` 离线回归门禁 |
| 交互与视觉记忆（43–48） | `backend/services/interaction_contracts.py` | `evaluate_local_request` Host/Origin/boot-token 本地请求守卫（421/403）；`DmStratum` 四象限 `allocate_dm_quota` 与 `build_two_hop_reply` 反导流合规桥；`SceneVisualMemoryBank` 账号视觉 DNA + 场景适配；`RETENTION_CONTRACTS`/`project_tool_output` TRACER 工具输出投影与 `should_escalate` 历史密度门控；`scan_evergreen_notes`/`build_revival_plan` 150 天常青翻新；`compute_review_etag`/`assert_review_etag` 双端审批乐观锁与 `build_terminal_decision_card` 终端决策卡 |
| 恢复与记忆装配（49–54） | `backend/services/recovery_contracts.py` | `build_revision_chain`/`render_revision_diffs` 零 LLM 版本演化 Diff 链与 `resolve_current_facts` supersedes 折叠；`classify_error_lifecycle`/`locate_critical_error` TRAJDEBUG 关键错误溯源回滚；`select_harness_card` 模型-Harness 适配与 `check_input_integrity` 脏输入校验；`combined_uncertainty`/`rank_outlines` MedMMV 大纲优选；`delete_memory_closure` MemCut 血缘传递闭包擦除；`compose_memories` MemComposer 拓扑排序与 Token 预算装配 |

审核接口已完成低风险接线：`GET /api/review/pending/{thread_id}` 返回当前 `review_etag` 与 `account_id`；`POST /api/review/submit/{thread_id}` 可选接收 `expected_account_id` 与 `expected_review_etag`，不匹配时返回 409 `ERROR_REVIEW_DECISION_INVALID`。不传这两个字段的旧客户端行为完全不变。其余契约为纯确定性函数/内存对象，暂不改变默认工作流、模型路由或发布路径。

### 第 10–12 期：决策与验证契约

| 模块 | 位置 | 能力 |
| --- | --- | --- |
| 决策门与动作校验（55–60） | `backend/services/decision_contracts.py` | JevAct 单次前向概率门（`evaluate_question_logprobs`/`jev_decision_gate`）与转人工清单 `evaluate_handoff_checklist`；`evaluate_stage0_skip`/`risk_aware_polish_gate` 阻断负向润色；`replay_ui_trace` GUI 轨迹复用/重写/拒绝；`sim_decision_sensitivity_gate` 排序敏感度判定；`filter_unusable_reply` 虚假执行自述拦截；`PHASE10_ROLLOUT` 四周落地矩阵 |
| 完成图与验证（61–66） | `backend/services/verification_contracts.py` | `audit_variant_claims` 跨变体争议与共识声明核查；`assert_typed_completion` Grounding/Coupling/Realization 类型化完成图；`MosaicSessionScheduler` 会话边际效用与数量惩罚；`scoped_revision` 首轮观点保护锁；`detect_card_rewind` 段落级不确定度回退；`build_bounded_query_batches`/`verify_metric_claims` 有界联合核账 |
| 优化与获客（67–72） | `backend/services/optimization_contracts.py` | `pareto_frontier`/`select_harness_presets` 通过率-成本-延迟三档 Harness；`CustomerBeliefState`/`detect_belief_trapping`/`recovery_actions` 私信显式信念与陷落恢复；`forecast_surprise`/`co_evolve_forecasts` 行动-预测协同；`plan_multimodal_deep_scout` 三跳图文深搜；`abstention_threshold`/`route_with_abstention` 非对称代价弃权；`recommend_boost` 自然流赛马转付费投流建议 |

本批 #55–#72 仍以纯确定性契约形式提供，尚未接入默认工作流；模型路由继续统一经 magpie `magpie-deepseek-v4.1-flash`，发布、私信配额与人工审核边界不变。

### 第 13–15 期：演化与韧性契约

| 模块 | 位置 | 能力 |
| --- | --- | --- |
| 演化与归因（73–78） | `backend/services/evolution_contracts.py` | `MetaWorkflowEvolver` 产物/Harness/模型路由三路瓶颈诊断与元原则沉淀；`PrerequisiteDAGExperimenter` 前置依赖闭包与循环/未知依赖校验；`assign_horizon_credit` 下游次优截断与反事实信用分配；`QueryFormerPcvrBridge` 四视图点击后收藏/私信转化预测；`TinyEvalCascade` 三阶段级联评测；`SharedConceptBottleneck` 跨模型共享概念字典 |
| 韧性与因果（79–84） | `backend/services/resilience_contracts.py` | `ControlFunctionCausalEstimator` 工具变量残差去混淆；`BeliefEntropySummaryGate` 摘要信念熵验收；`evaluate_stress_window` 限流高压线性 ReAct 降级；`plan_tool_recovery` ToolMaze 能力替代路由；`WorkspaceState` 文件化有界快照与 `build_bounded_context`；`run_metamorphic_chaos` 动作蜕变关系混沌压测 |
| 对齐与监督（85–90） | `backend/services/alignment_contracts.py` | `plan_compaction_anchor`/`apply_compaction_anchor` 压缩后合规重锚；`evaluate_harness_patch` 模块化规则补丁与 Token 膨胀门禁；`GainCtrlEarlyStopper` 剩余收益早停；`channel_homophily`/`accept_profile_update` HARP 四通道双画像验收；`build_afftom_thread_state`/`compose_afftom_reply` 多方评论区心智推理；`retrieve_cultural_hints`/`cultural_judge_score`/`quality_framing_score` CUE-MT 文化检索评判与质量差异化叙事 |

本批 #73–#90 同样保持纯确定性契约，不改变默认工作流、模型路由或发布/私信/审核边界。

### 第 16–17 期：记忆与监督契约

| 模块 | 位置 | 能力 |
| --- | --- | --- |
| 记忆与召回（91–96） | `backend/services/memory_contracts.py` | `PearlGramState` 预测误差定向选择性遗忘（仅衰减惊奇维度，检测延迟 1 次交互）；`evaluate_stream_event` 执行期流式记忆哨兵（静默/补充/提交前拦截）；`remind_compound_recall` ReMind 多跳复合线索召回与充分性自终止；`scan_presuppositions`/`build_presupposition_safe_reply` 反预设隐私环阻断；`isolate_fork_context` 抗自条件化失败上下文隔离与负向约束提取；`EpicPreferenceIndex` 亚 MB 偏好索引；`evaluate_visual_trajectory` 视觉锚定四维评测 |
| 监督与成熟度（97–102） | `backend/services/supervision_contracts.py` | `compute_aoi` 智能体监督指数与人工负担核算；`rehearsal_gate` 影子排练自动化委派门；`amortized_voi`/`select_questions` 跨期摊销主动提问；`PreCoMemConsolidator`/`promote_hypothesis` MAINTAIN/PROFILE/CORRECT 三态候诊室；`compile_reasoning_state` 事实-关系-推理三层记忆应用指令；`detect_knowledge_gaps`/`build_gap_highlights`/`insert_source_card` 混合主动知识缺口高亮；`evaluate_maturity` 五层内核成熟度计分卡（33 项方案 + 9 项门禁） |

本批 #91–#102 仍为纯确定性契约。按红队审查结论，#91 PEARL 属规模门控项（累计 ≥150 篇笔记或 ≥500 组入站私信后启用），#92 流式记忆仅落地契约、不新增常驻记忆 Agent，#100 不引入 RL 训练的状态策略，记忆统一收敛为单一三阶段管线。

### 第 18 期：Tier-1 生产接线（本地护栏与润色门）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 本地请求护栏（#43） | `backend/api/local_guard.py`、`backend/api/app.py`、`backend/api/routes/realtime.py` | `XHS_LOCAL_GUARD=1` 时注册 Host/Origin 强校验中间件并守卫 `/ws` 握手：非 loopback Host 返回 421，非白名单 Origin 的状态变更与缺失 Origin 的 WebSocket 握手返回 403（`ERROR_LOCAL_REQUEST_REJECTED`）。`XHS_LOCAL_GUARD_TOKEN_REQUIRED=1` 时额外要求 `x-xhs-boot-token` 头，令牌由 `ensure_boot_token()` 生成到 `~/.xhs_growth_agent/boot.token`（0600） |
| 风险感知润色门（#56） | `backend/services/polish_gate.py`、`backend/agents/copywriter.py` | `XHS_POLISH_GATE=1` 时 `_apply_de_ai_taste` 先做零 API 的 PLAD 初稿体检：人类语感 ≥ 0.82 直接跳过 `TaskType.POLISH`（`de_ai_method=skipped_stage0_human_like`）；润色后人类语感提升 < 0.03 或丢失语义锚点时回退初稿（`de_ai_method=reverted_*`），仅达标才采纳。决策落 `copy_content.de_ai_polish_gate` |

两个开关默认关闭，关闭时 `submit_review`/发布/私信/模型路由与既有行为逐字节一致；开启后所有拒绝也走统一 `ApiResponse` 错误信封。

### 第 19 期：发布前耦合校验（Interlock）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 发布前耦合校验（#62） | `backend/services/publish_preflight.py`、`backend/agents/nodes/publish_gate.py` | `XHS_INTERLOCK_PREFLIGHT=1` 时 `publish_gate` 在询问人工之前先跑一次确定性 Interlock 检查：正文的「图 N / 第 N 张图」必须有对应卡面、`左滑` 必须有多图、正文承诺的「置顶评论」必须有已排期的置顶动作、「蒲公英/合作」必须有已确认的披露。不满足时直接拒绝（`error_code=interlock_incomplete`、`phase=CANCELLED`、`is_blocking`），写一条 `publish_refused` 审计事件，并把报告落 `publish_preflight`；检查通过时报告同样落状态，并在人工审批载荷 `publish_summary.interlock` 里展示 |

该检查只读工作流状态，不调用 LLM、不联网、不写库。开关关闭时节点返回值与 interrupt 载荷不出现任何新键，发布路径与既有行为逐字节一致。被阻断后的处置：补齐对应卡面或先排期置顶评论/披露，再重新进入发布门。

### 第 20 期：出站话术护栏（状态自述与隐私预设）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 未可用回复过滤（#59） | `backend/services/reply_guard.py`、`backend/tools/xhs/engagement.py` | `XHS_REPLY_GUARD=1` 时，`comment_replier` / `dm_handler` 在调用平台**之前**先跑 `filter_unusable_reply`：回复声称「已查好/已锁定/已登记」等动作完成态、但本轮没有任何成功工具回执（`succeeded` + 实体 ID/明细）时拒绝；「亲亲稍等」这类零信息量套话同样拒绝 |
| 隐私预设护栏（#94） | 同上 | 把客户本轮没提过的敏感属性当既定前提复述（带老人/带孩子、预算紧、高反晕车、学生党宝妈等）会按分句删除，只发保留部分；删空（`presupposition_scrub_emptied_reply`）或删成套话（`hollow_reply_after_scrub`）则整体拒绝 |

拒绝走既有「判决作为答案」通道：抛 `DomainOutcome`（`status=blocked`、`error_code=reply_guard`、永不自动重试），payload 带完整 `reply_guard` 报告与目标回显，**不会**降级成 `{"success": False}` 字典（避免第二个归一化站点）。命中隐私改写时发送改写后文本，返回字典追加 `reply_guard`，其中 `reply` 是实际发出的文本。开关关闭时两个工具的入参、返回值与异常路径逐字节一致，也不新增任何键。护栏全程零 LLM、零网络、零状态。

### 第 21 期：选题 GEO 空白度打分（GEO-CiteScore）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 空白度打分（#37） | `backend/services/geo_signals.py`、`backend/tools/analysis/topic_scorer.py`、`backend/agents/content_strategist.py` | `XHS_GEO_SCORING=1` 时 `topic_scorer` 复用**已经抓取**的 50 条搜索命中与关键词热度行，为候选关键词算四个信号——`intent_specificity`（长尾/问句度）、`search_demand`（命中数 + 赞/20）、`supply_density`（赞数同时达到本批中位数与 1k 门槛的占比）、`evidence_dispersion`（`1 - 前三/总量`）——再交给 `visibility_contracts.geo_cite_score` / `rank_geo_keywords` 排序，产出 `geo` 块（`best_keyword`、`best_score`、`signals`、`candidates`、`recommendation`） |
| 排序与提示 | `backend/agents/content_strategist.py` | 收藏优先排序保持不变：`GEO` 只在收藏预测与热度都相同的条件下破平（开关关闭时第 3 键恒为 -1，顺序与线路前完全一致），并在候选行追加「GEO空白 0.81（长尾词）」 |

该打分是确定性的：同输入必得同输出，不采样、不重试、不调模型；平台读不到时 `topic_scorer` 仍按既有逻辑拒绝打分，本模块绝不编造度量（无命中即报零供给/零碎片度，而不是给一个好看的中间值）。开关关闭时返回字典不出现 `geo` 键，`content_strategist` 的 prompt 也逐字节不变。

### 第 22 期：私信配额因果增益分配（DM Uplift）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 四象限分层（#44） | `backend/services/dm_uplift.py`、`backend/tools/xhs/engagement.py` | `XHS_DM_UPLIFT=1` 时，`dm_handler` 在开浏览器之前把这条入站私信分到四层：`persuadables`（值得用五槽位跟进）/`sure_things`（一条汇总卡即可）/`lost_causes`（公开评论回复即可）/`sleeping_dogs`（有敌意，静默）。分层与动作直接复用 `interaction_contracts.classify_dm_candidate` / `allocate_dm_quota`，每日配额仍由 `XHS_DM_DAILY_LIMIT` 与 `check_dm_quota` 结算 |
| 拒绝与报告 | 同上 | `lost_causes` 不发私信（`error_code=dm_quota_preserved`、`hint=public_reply_only`），`sleeping_dogs` 不发（`error_code=dm_uplift_blocked`、`hint=silent_block`）：两者都走 `DomainOutcome` 判决通道，不开浏览器、不消耗配额。放行时返回字典追加 `dm_uplift`（`priors=fixed`、分层、动作、`quota_cost`、`may_send`、信号） |

这里的先验是**固定表**，不是拟合出来的转化率：手头十几篇笔记、百来个联系人没有可训练的样本，拟合出来的数字每周都在动。它只用于判断「这条私信现在值不值得占用一个稀缺配额」，报告里显式标 `priors: fixed` 就是为了不让它被当成预测。

证据不足时绝不拦截：只有入站原文、已填槽位或粉丝兴趣至少提供了一项独立信号（`evidence_sufficient`），才会按分层拒绝；否则照常发送，只在报告里记下分层。为此工具新增可选入参 `inbound_message`（默认空，旧的调用方式不变）。开关关闭时两个工具的入参、返回值与异常路径逐字节一致，也不新增任何键；分层全程零 LLM、零网络、零状态。

### 第 23 期：记忆写入链路（改稿差异链与候诊室）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 事实链与状态跃迁（#49） | `backend/services/memory_chain.py`、`backend/agents/analyst.py` | `XHS_MEMORY_CHAIN=1` 时，`analyst` 的每条新观察先与已有事实做字符/词重叠匹配：重叠不足 `0.5` 视为**新事实**；与旧信念矛盾且矛盾置信 `>=0.8` 才替换（新记录 `supersedes` 指向被替换版本），`0.4~0.8` 之间只进候诊室。写入报告走 `ObservationRoute`（action/surprisal/belief_id/fact_id/hypothesis_id/reason/stored/corroborated） |
| 候诊室（#99） | 同上 | `PROFILE` 只写候诊室、**不写长期记忆**——一次数据抖动不该变成下周的可执行结论。假设需累计 `>=2` 次印证且横跨 `>=2` 个不同 ISO 周才晋升（同周多篇笔记只算一周证据），晋升后才生成 `supersedes` 新事实 |
| 改稿差异链（#49） | `backend/memory/hy/recall.py`、`backend/agents/content_strategist.py` | 召回命中的 hy-memory 事实若与已学习的改稿 span（`port_learning` 命名空间）匹配（包含原文或重叠 `>=0.6`），在事实后附 `旧「…」→ 新「…」`（含人工给的改稿理由），零 LLM 调用；不匹配则原样返回 |

纠正由**显式矛盾证据**驱动，而不是文本差异：价格/档期改动（«旺季提前 7 天» → «提前 14 天»）几乎完全重叠，任何基于困惑度的判定都到不了替换阈值。所以调用方给出矛盾置信，本模块按档位升级；没有矛盾证据时的 `surprisal` 仍由 `supervision_contracts` 计算并原样上报。

全部确定性：匹配用字符/词重叠，不用 embedding，不调模型、不发网络请求。开关关闭时 `analyst` 的写入、`content_strategist` 的召回文本与返回字典逐字节不变；`analyst` 未拿到 `account_id` 时也不走链路。

### 第 24 期：账号视觉记忆（品牌 DNA 与场景反馈）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 品牌视觉 DNA（#45） | `backend/services/visual_memory.py`、`backend/agents/visual_designer.py` | `XHS_VISUAL_MEMORY=1` 时，设计前先读账号锚点（主色/辅色/强调色、主标题字重比、固定主视觉主体、禁用元素）与场景偏好版式并注入提示；**首篇运行**把设计者实际产出的方案冻结为 DNA（`ensure_dna`），之后任何调用都原样返回、永不覆盖 |
| 锚点落地与漂移 | 同上 | 方案缺色板/缺字重比/缺版式时才用锚点补齐（记 `filled`）；与锚点冲突只记 `drift`（`palette_off_anchor` / `palette_partial` / `title_weight_off_anchor`）并追加 `revision_hints`，不静默改写设计者选择；报告写入 `visual_plan["visual_memory"]` |
| 场景反馈（#45 写侧） | `backend/agents/analyst.py` | 复用已有 outcome gate 的 `collect_ratio`/`view_ratio`：样本 `<3` 或无基线时**不动权重**；否则按 `0.7*收藏差 + 0.3*浏览差`（各自裁剪到 ±1）让 `SceneVisualMemoryBank.adapt_scene` 移动该场景权重（`0.5~2.0` 有界）并持久化。写失败只 warning，绝不影响复盘节点 |

场景解析只有 `scene_for(niche, content_type)` 一处，读写两侧落到同一场景；记忆只落 BaseStore（命名空间 `accounts/{id}/visual_memory`，键 `dna` 与 `scenes`），不新增数据表。全程确定性：不调模型、不调视觉模型、不做 embedding。开关关闭时设计提示与 `visual_plan` 不新增任何键，`analyst` 不读写视觉记忆。

### 第 25 期：工具负载预算（TRACER 投影与保留率账本）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 契约对齐（缺口修复） | `backend/services/tool_budget.py` | `RETENTION_CONTRACTS` 的键是迁移前的工具名（`xhs_trending`），网关用的是能力 id（`xhs.trending`），按能力名查表**永远查不到**，契约自落地起就是死代码。`CAPABILITY_CONTRACTS` 是唯一别名表，`contract_for()` 是唯一翻译点；测试同时钉住"别名 → 真契约键"与"别名 → 真能力"，任一侧改名都会红。`analytics_reader` 今天没有对应能力，登记在 `UNMATCHED_CONTRACTS` 里而不是删掉 |
| `report` 档（只测不裁） | `backend/tools/runtime/gateway.py` | 成功调用后计算投影报告（原始/投影字符、保留率、**本来会丢弃的键**），写进 `ToolResult.projection` 与 trace 事件的 `payload_chars`/`projected_chars`/`retention_ratio`/`projection_dropped`。`value` 原样返回——这一档只回答台账 #46 的"27% 保留率"在本部署是否成立，不动任何调用方 |
| `trim` 档（可选裁剪） | 同上 | 仅对**有契约且形状为 mapping** 的结果把 `value` 换成投影负载，完整负载放进 `ToolResult.full_value` 供调用方取回。list / 标量形状只测不裁：`xhs.trending`、`xhs.competitor_analyzer` 返回 `list[dict]`，逐行裁字段会改变行语义，属于丢数据 |

开关 `XHS_TOOL_BUDGET`：不设或 `off` 为默认（不计算、结果不多字段、trace 事件键集合与今天完全一致）；`report`（`1`/`true`/`yes`/`on` 同义）；`trim`。`degraded` 在裁剪**之前**判定，否则裁掉 `degraded` 键会把"部分数据"伪装成完整结果。全程零模型、零网络、零新依赖，不调用任何工具实现、不改任何 call site。

### 第 26 期：审核页账号绑定与版本 ETag（前端回传）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 回显守卫字段（#39） | `frontend/src/api/reviewGuard.ts`、`frontend/src/stores/review.ts` | 待审详情里的 `review_etag` 与 `account_id` 在提交决定时原样回传为 `expected_review_etag` / `expected_account_id`；缺失就**不发**这两个字段（空串等于"不校验"，绝不等于"校验空值"）。后端 409 断言自第 7 期就存在，但前端此前从不回传，等于线上永不触发 |
| 守卫失败判定 | 同上 | 只有外层 `ERROR_REVIEW_DECISION_INVALID` 且内层 `details.code` 是 `stale_review_etag` / `account_binding_mismatch` 才算守卫失败；`shouldRetryReview` 让 `retryWithBackoff` 对这类确定性 409 立即停手，不再空转重试 |
| 失败后刷新 | `frontend/src/stores/review.ts`、`frontend/src/views/Review.vue` | `refreshAfterGuardFailure` 重拉待审详情：仍待审就原地刷新行（带上新 etag，下一次点击即可成功）；已被别处处理（`ERROR_REVIEW_NOT_PENDING` / `ERROR_WORKFLOW_NOT_FOUND`）就从待审队列移除。`guardRecovery = {threadId, kind, stillPending}` 在界面转成三种提示：已刷新待重提 / 已从队列移除 / 账号不一致 |

断言比对的是**工作流所属账号**（`values["account_id"]`），不是发布账号：发布时的账号选择器本来就允许把这条笔记发到另一个账号（见 `frontend` 多账号契约），上一版后端拿 `publish_options.account_id` 去比对，跨账号发布会变成假 409。`test_cross_account_publish_is_not_blocked_by_binding` 钉住这条语义。

前端五个新 i18n 键中英双语同步（`2380 keys` 一致）。本机沙箱内 vitest 起不来（esbuild 需要子进程，`spawn EPERM`，与 `scripts/ci_local.py` 里 vitest 被 SKIP 的既有记录一致），因此前端验证走 `npm run type-check`（vue-tsc）+ `npm run i18n:check`，新增的三个 spec 另用 `tsc --noEmit` 单独类型校验。

### 第 27 期：MemCut 传递闭包擦除（记忆血缘与删除接线）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 记忆血缘（#53 写侧） | `backend/memory/store.py`、`backend/services/memory_chain.py`、`backend/agents/analyst.py`、`backend/agents/trend_scout.py`、`backend/agents/publisher.py` | 每条从一次运行派生出的长期记忆都写入 `source_turn_ids`（工作流 `thread_id`）：洞察、受众偏好、策略笔记、避坑池、内容历史、事实链/候诊室/晋升事实。同一文本被再次写入时取**并集**，后来的运行不会覆盖先前运行的血缘 |
| 单次运行擦除（#53 生产调用点） | `backend/services/memory_erasure.py`、`backend/api/routes/_wf_application.py` | `DELETE /api/workflow/{thread_id}` 先按血缘算传递闭包：删除与该运行有关、以及被这些记录再次引出的记忆；随后清掉 `("artifacts", thread_id)` 全部正文、`workflow_events`、按线程存的行（质量评测/评测样本/执行租约/互动效果）、LangGraph checkpoint 与历史 JSON 文件。响应新增 `erasure` 报告（`deleted_memory_records` / `expanded_turns` / `residual_recovery_rate` / `complete`）。失败时工作流行不删，请求可重试 |
| 账号级彻底清库（#53 客户请求） | 同上、`backend/api/routes/accounts.py`、`backend/db/erasure.py` | `DELETE /api/accounts/{account_id}` 先做账号清扫：`("accounts", account_id, ...)` 下**全部**记忆（含没有血缘的旧数据）、该账号所有线程的 artifacts、事件、checkpoint、历史文件，以及按 `account_id`/`thread_id` 存的业务表（创作记忆、创作者模型与决策、统计数据、评测样本、互动效果、工作流行）。启用可选 hy-memory 时也经其 SDK 删除外部记忆；删不掉的记录会让报告 `complete=false`。扫完才删账号行；中途失败保留账号行以便重试 |
| 历史孤儿回收 | `backend/services/memory_erasure.py` | 账号清扫会枚举 artifacts 命名空间，按 `xhs_{account}_{8hex}` 解析归属：即使某线程的工作流行在本期之前就被删掉，其正文也不会成为永久残留 |

单次运行擦除对**没有血缘**的旧记忆采取保留策略：没有任何证据把它与本运行关联，强行删除会误伤其他运行的数据；这类数据由账号级清扫兜底。工作流闭环只删除被闭包命中的记录，因此同一账号其他运行的记忆不受影响。账号清扫遇到该账号仍有 `running` 工作流时直接拒绝（与删除单个工作流同一规则）：否则运行中的任务会在清扫后继续写入，把已删数据重新长出来。`delete_memory_closure` 仍是纯确定性函数：不调模型、不发网络；擦除服务只负责把存储投影成带血缘的记录、执行删除并产出可复核报告。两个删除接口的响应都是**追加** `erasure` 键，旧的 `thread_id`/`message`/`deleted` 字段不变。

### 第 28 期：JevAct 前向决策门（发布 / 私信交接）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 发布前是非题集（#55） | `backend/services/jev_gate.py`、`backend/agents/nodes/publish_gate.py` | `XHS_JEV_GATE=1` 时，`publish_gate` 在 Interlock 之后、询问人工/自动放行之前回答固定问题集：文案是否含电话/邮箱/微信/证件号、合规词表是否已判阻断、标题/正文是否仍有「待补充/TBD」占位符。命中即拒绝（`error_code=jev_gate_blocked`、`phase=CANCELLED`、`is_blocking`），写 `publish_refused` 审计事件；通过时 `publish_jev` 落状态，人工审批载荷 `publish_summary.jev` 可看到逐题答案 |
| 私信交接门（#55） | `backend/services/jev_gate.py`、`backend/tools/xhs/engagement.py` | 同一开关下，`dm_handler` 在打开浏览器之前回答交接题集：外链、站外联系方式、未核实报价、越权承诺；当调用方给出五槽位资格状态时，还要求日期/租期/车型/预算/取车区域全部就位。不通过抛 `DomainOutcome`（`error_code=jev_gate`、永不自动重试），不发私信、不耗配额；通过时返回字典追加 `jev_gate` 报告 |
| 单次前向概率路径 | `backend/services/jev_gate.py` | 本地确定性证据编码为有限对数概率（`0` / `-20`）交给既有 `jev_decision_gate` 聚合；调用方可用 `jev_logprobs`（发布从 state、私信从工具入参）覆盖同一问题的答案，让真实的一次前向探测走契约的 softmax/阈值判定。没有证据的问题保持 `known=false`，按契约**不单独阻断** |

本地答案是「确定性证据 → 确定的是/否」，不是伪造的模型概率：只有在文案里真的匹配到隐私模式、合规阻断或占位符时才阻断；没有探测结果的问题明确标为未知。开关关闭时 `publish_gate` 的返回值/中断载荷与 `dm_handler` 的入参、返回值、异常路径逐字节不变，两条路径都不新增键。

### 第 29 期：VeriHarness 共识声明挑战（多变体无证据断言）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 生成期审计（#61） | `backend/services/claim_audit.py`、`backend/agents/version_generator.py` | `XHS_CLAIM_AUDIT=1` 时，A/B/C 生成后把每个变体里**价格/政策句**的标题+正文抽成数字/事实断言（「7 天行程」这类偶然数字不在范围内），与本次运行**真正收到的材料**（brief 原文与结构化卖点、博主笔记、趋势/竞品标题）对账。多变体全票通过、但材料里找不到支撑的价格/政策断言记为 `claim_audit.consensus_unsupported`，报告落 state 供评审与 API 展示 |
| 发布期挑战（#61） | `backend/services/claim_audit.py`、`backend/agents/nodes/publish_gate.py` | 同一开关下，`publish_gate` 在发布前复核：人工确认路径把报告带进 `publish_summary.claims`，由人工决定；**无人工在场的 `auto_publish` 真发布会直接拒绝**（`error_code=claim_challenge_unresolved`、`phase=CANCELLED`、`is_blocking`），写 `publish_refused` 审计事件。`dry_run` 不受影响（不外发，无不可逆后果） |
| 证据边界 | 同上 | 生成文案永远不能作为自己的证据；没有 `content_versions` 的旧线程/单版本线程把已选文案当作唯一变体审计，仍然只在断言没有任何材料支撑时阻断 |

全票通过不是证据。开关关闭时 `version_generator` 的返回字典与 `publish_gate` 的返回值/中断载荷都不出现 `claim_audit`/`claims` 键，也不新增任何拒绝路径。审计另修了一处契约匹配缺陷：`"500"` 不再被 `"1500"` 当作证据（按独立数字 token 匹配，而非子串包含）。

### 第 30 期：多账号矩阵防碰撞（跨账号撞题 / 模板复用）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 矩阵台账 | `backend/agents/publisher.py` | 发布成功后写入的 `content_history` 记录新增 `body_excerpt`（≤300 字）与 `visual_template`，作为跨账号比对的唯一台账；不新增表、不新增文件 |
| 发布前比对（#38） | `backend/services/collision_guard.py`、`backend/agents/nodes/publish_gate.py` | `XHS_MATRIX_COLLISION=1` 时，`publish_gate` 枚举所有账号的 `content_history`（排除本账号），用既有 `detect_cross_account_collisions` 在 72h 窗口、0.55 相似度、4h 最小间隔下比对当前标题+正文与视觉模板 |
| 阻断与报告 | 同上 | `topic_similarity` / `visual_template_reuse` 直接拒绝（`error_code=matrix_collision`、`phase=CANCELLED`、`is_blocking`），报告落 `matrix_collision` 并写 `publish_refused` 审计事件；仅 `schedule_too_close` 的发现只报告不阻断，避免矩阵无法连续发布。人工确认也不能绕过内容撞题（确认不能把两条笔记变成不同内容） |

存储不可读时按「未检查」处理并记 warning，不会把读失败伪装成干净通过；开关关闭时不枚举跨账号记忆、不新增键、不新增拒绝。

### 第 31 期：压力窗口重试治理（限流/超时下停止放大负载）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 压力窗口（#81） | `backend/services/stress_policy.py` | `XHS_STRESS_GOVERNOR=1` 时，Tool Gateway 每完成一次调用就记录 `ok / rate_limited / timed_out` 到进程内 5 分钟滑动窗口（最多 200 条）；`rate_limited` 由平台错误文案（429、Too Many Requests、频繁、限流等）确定性识别 |
| 重试封顶 | `backend/tools/runtime/gateway.py` | 调用开始时用既有 `evaluate_stress_window` 判定：窗口内限流/超时失败占比 >15% → `linear_react`，本次调用最多尝试 1 次（不再按声明 `max_attempts` 重试）；健康窗口保持声明策略。事件追加 `stress_mode` / `stress_lambda` / `retry_cap`，agent 与排障侧能看到这次为什么没重试 |
| 默认边界 | 同上 | 开关关闭时不记录窗口、不改重试次数、`invoke` 事件键集合与今天逐字节一致；压力窗口是进程内状态，重启即清空，不新增表/文件 |

压力治理只减少**重试放大**，不改变单次调用的超时预算、不吞掉最后一次失败；达到封顶后仍按原样返回 `ok=false` 与 `error_kind`。

### 第 32 期：常青笔记唤醒（Lindy 式旧帖翻新建议）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 笔记投影（#47） | `backend/services/evergreen.py` | 把已导入的 NoteStats（`published_at` / `views` / `collects`）投影成既有契约需要的 `age_days` / `collect_rate` / `search_traffic_delta`；收藏率按 `collects/views` 计算，搜索流量字段平台未提供时按 0 处理，不虚构下滑 |
| 唤醒扫描 | 同上 | `XHS_EVERGREEN_REVIVAL=1` 时调用 `scan_evergreen_notes`：发布 120–180 天、收藏率处于前 25% 的笔记，或搜索流量下滑 >25% 的笔记进入候选；对每个候选调用 `build_revival_plan` 生成 20% 成本的姐妹篇翻新方案（年份后缀、置顶评论、需刷新字段） |
| 只读出口 | `backend/api/routes/analytics.py` | `GET /api/analytics/creator-stats/{account_id}` 在开启时新增 `evergreen` 字段（`checked/scanned/candidates/plans`）；关闭时响应键集合不变，也不做扫描。只读建议，不自动发布、不改笔记、不写库 |

候选只说明「值得翻新」，不构成发布动作；是否执行仍由运营在选题/创作流程里决定。

### 第 33 期：安全门禁可视化（哪些守卫真的开着）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 门禁清单 | `backend/services/gate_inventory.py` | 维护全部 opt-in 安全开关的单一清单：`key / env / category / description / enabled`。只读布尔值，不读取/返回任何环境变量值、token 或密钥，也不导入门禁模块（避免清单本身产生副作用） |
| 状态接口 | `backend/api/routes/system.py` | 新增 `GET /api/system/safety-gates`（需登录）：返回门禁清单的启用状态、启用数量、分类（publish/content/dm/memory/runtime/quality/security/governance）；清单当前 30 项，随门禁增加自动扩展 |
| 最近阻断 | `backend/db/workflow_events.py` | 同一接口按 `window_hours`（默认 24h，1–168）统计 `publish_refused` 审计事件的 reason 分布，让「开了但从未触发」与「一直在拦」在运维视图上可区分；Postgres 不可用时回落到进程内事件，读取失败返回空计数并记 warning，不影响接口 |

接口只暴露开关是否开启和最近阻断计数，不暴露策略细节；所有门禁默认关闭的默认行为不变。

### 第 34 期：设置页安全门禁面板（只读运维视图）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 前端接口 | `frontend/src/api/system.ts` | 新增 `getSafetyGates(windowHours)` 与 `SafetyGatesResponse` 类型，读取第 33 期的 `/api/system/safety-gates` |
| 设置页面板 | `frontend/src/components/settings/SafetyGatesPanel.vue`、`frontend/src/views/Settings.vue` | 设置页新增「安全门禁」标签（`/settings?tab=safety-gates`）：按 publish/content/dm/memory/runtime/quality/security/governance 分组展示当前 30 个守卫的开关状态、env 名与服务端说明；顶部显示「已开启 N / 总数」，底部显示窗口内 `publish_refused` 的 reason 计数；加载失败提供重试 |
| 只读与可访问性 | 同上 | 无开关、无输入框、无保存动作（不修改任何 env）；状态同时用文字「已开启/已关闭」与 `data-enabled` 表达，不只靠颜色；分组使用 `aria-labelledby` 标题 |

面板只读展示，不提供启停按钮——门禁仍由部署时的环境变量控制，避免运营在页面上误开/误关安全边界。

### 第 35 期：评审知识缺口提示（缺关键词 / 数字无来源）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 缺口检测（#101） | `backend/services/gap_hints.py` | `XHS_GAP_HINTS=1` 时，把标题+正文投影给既有 `detect_knowledge_gaps`：brief `required_keywords` 里未出现在文案中的关键词记为 `missing_required_topic`（high）；文案里出现但 brief/笔记/趋势材料中没有同 token 来源的「数字+单位」记为 `unsupported_metric`（medium） |
| 来源卡片 | 同上 | 用 `build_gap_highlights` 把相关 brief 片段作为 source card 附在每个缺口下；证据复用 `collect_claim_evidence`，生成文案与 content_plan 不作为来源 |
| 评审出口 | `backend/api/routes/review.py` | `GET /api/review/pending/{thread_id}` 在开启时新增 `gap_hints`（`checked/gaps/highlights/required_topics/supported_metrics`）；关闭时响应键集合不变 |
| 评审 UI | `frontend/src/components/ReviewGapHints.vue`、`frontend/src/views/Review.vue` | 评审展开页在文案预览下显示只读提示条：缺口 token、严重度、原因与来源卡片；无输入/保存控件，不自动改写文案 |

提示只帮助人工发现问题，不阻断审核、不改文案；是否修改仍由运营决定。`metric_tokens` 同时成为 `detect_knowledge_gaps` 的公开数字提取入口，避免生产和服务各写一套正则。

### 第 36 期：代价感知弃权（低分 approved 转人工）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 弃权决策（#70） | `backend/services/abstention_gate.py` | `XHS_ABSTENTION_GATE=1` 时，对 `evaluation_result` 的 `overall_score` 计算 `p_error=(100-score)/100`，用既有 `route_with_abstention` 与固定成本矩阵（`abstain_cost=1`、`compliance_error_cost=5`，阈值 16.7%）判断 `auto_pass`/`abstain` |
| 路由一致性 | `backend/graph/routers.py` | `evaluator_requires_human` 在质量 approved、资格通过后增加弃权判断：`abstain` → 复用现有 `__end__` + `PAUSED` + `pause_reason=evaluator_fail_closed` 人工通道；`auto_pass` 保持原路由。节点与路由共用同一谓词 |
| 可见性 | `backend/agents/nodes/evaluator.py` | 开启时把 `evaluation_result.abstention`（score/p_error/threshold/期望成本/action/reason）写入状态并随评估事件下发，人工能看到为什么被转人工 |

只对「已 approved 但分数低于 83.3」这一窄带生效：显式 rejected/needs_revision/degraded 仍走原有 fail-closed；开关关闭时不新增报告、不改变路由。

### 第 37 期：两跳私信漏斗（防站外引流）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 两跳改写（#43–#48） | `backend/services/dm_two_hop.py` | `XHS_DM_TWO_HOP=1` 时，`dm_handler` 在回复护栏之后、JevAct 门之前重写 outbound：用既有 `build_two_hop_reply` 剥掉电话/邮箱/URL/微信等站外联系方式，追加「更多细节在置顶第2张图，戳头像发【关键词】领档期表」的站内引导 |
| 关键词 | `backend/tools/xhs/engagement.py` | `two_hop_keyword` 参数控制引导关键词（默认「档期」）；结果返回 `two_hop` 报告（`applied` / `had_external_contact` / `keyword`） |
| 边界 | 同上 | 空回复不替换成纯引导；关闭时回复原样发送、不新增 `two_hop` 键。改写后的最终 outbound 才交给 JevAct 门与平台，避免「检查的是旧文本、发的是新文本」 |

两跳只把对话留在站内，不放宽任何发送权限：审批三件套、JevAct、DM Uplift、回复护栏仍按原顺序运行。

### 第 38 期：类型化完成图审计（文案引用与视觉计划对不上）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 完成图审计（#62） | `backend/services/completion_audit.py` | `XHS_COMPLETION_AUDIT=1` 时对标题+正文运行既有 `assert_typed_completion`：正文引用「图 N / 第 N 张图」但 `image_prompts` 没有该图，或说「左滑」但轮播不足 2 张 → coupling 缺陷 |
| 发布阻断 | `backend/agents/nodes/publish_gate.py` | 仅 `referenced_card_missing` / `left_swipe_without_carousel` 为阻断项：无人值守真发布拒绝（`error_code=completion_incomplete`、`phase=CANCELLED`、`is_blocking`），报告落 `completion_audit` 并写 `publish_refused` 审计事件；`dry_run` 只报告不拒绝，人工确认也不能绕过（确认不能把缺失的图变出来） |
| 提示项 | 同上 | 「置顶评论」「蒲公英/合作披露」等 realization 提示只报告不阻断——视觉计划尚未建模全部调度面，避免把可手工完成的动作误判为发布缺陷 |

审计只覆盖「文案承诺 vs 视觉计划」的客观耦合，不评价文案好坏；关闭时响应不新增 `completion_audit` 键、不新增拒绝。

### 第 39 期：状态压缩规划（热/温/冷保留视图）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 分层契约（#41） | `backend/services/state_compaction.py` | 把工作流注册表行投影成 `plan_storage_tier` 需要的 `age_hours/status/snapshots_collected/snapshot_target`，再调用既有 `build_state_compaction_plan` 汇总 hot/warm/cold 与预计行缩减 |
| 只读接口 | `backend/api/routes/system.py` | 新增 `GET /api/system/state-compaction-plan`（需登录，支持 `account_id` / `limit`）：返回每线程的 tier/checkpoint_folding/retain_full_events/archive_format 与汇总；数据库不可用或读取失败返回 `available=false` + reason，不报 500 |
| 边界 | 同上 | **只规划不执行**：不删除、不折叠、不迁移任何行。注册表没有 Ripple 快照计数时按 0 处理（意味着暂不折叠），不虚构完成度 |

真正执行压缩仍需单独的人工维护操作；接口只把「哪些 run 该热/温/冷、预计能省多少」变成可见视图。

### 第 40 期：预测惊喜度校准（Ripple 预测 vs 实际表现）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 惊喜度（#71） | `backend/agents/analyst.py` | `ripple_comparison` 在原有偏差率之外，用既有 `forecast_surprise` 计算 reach / engagement 的 log1p 空间绝对惊喜度；它是尺度无关的，小账号 10 倍偏差与大账号 10 倍偏差同样处理 |
| 协同演化分桶（#72） | 同上 | 用 `co_evolve_forecasts` 把 reach/engagement 分到 `reinforce` / `calibrate` / `blind_spots`，随 `analytics["ripple_comparison"]["co_evolution"]` 下发，供后续选题/预测校准使用 |
| 边界 | 同上 | 只新增分析字段，不改变发布/审核/预测路由；没有 `ripple_prediction` 时行为与今天一致（返回空 comparison） |

校准只描述「这次预测偏了多少、属于哪类偏差」，不自动改写 Ripple 预测模型；真正的模型更新仍需人工决定。

### 第 41 期：自动通过排练证据（shadow 决策 vs 人工决策）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 人工决策落事件 | `backend/api/routes/review.py`、`backend/db/workflow_events.py` | `POST /api/review/submit` 在恢复图之前写一条 `review_submitted` 事件（thread_id / decision / account_id / dry_run / user_id）；新增同名 kind 到 `EVENT_KINDS`，事件写入仍是 best-effort |
| 配对与排练（#97） | `backend/services/rehearsal.py` | 按 thread_id 把 `review_submitted`（人工）与 `evaluator_samples`（shadow）配对，映射 approved/revision 为布尔，调用既有 `rehearsal_gate`（≥20 样本、≥95% 一致才 `promote`） |
| 只读视图 | `backend/api/routes/system.py` | 新增 `GET /api/system/auto-approve-rehearsal`（需登录，`limit` 控制回看事件数）：返回 `paired / review_events / evaluator_samples / rehearsal`、当前 `AUTO_APPROVE_LOW_RISK` 开关状态、最小样本与阈值；DB 不可用返回 `available=false` |
| 边界 | 同上 | **只报告不执行**：不自动打开/关闭 auto-approve，不改写任何评审决定。`XHS_AUTO_APPROVE_REHEARSAL` 强制门控等到样本足够后再单独引入 |

排练视图把「够不够格提升自动化」变成可见证据；在样本不足或一致率不达标时，它明确返回 `insufficient_samples` / `agreement_below_threshold`，而不是给出乐观结论。

### 第 42 期：自动通过排练门控（证据不足就退回人工）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 强制门控（#97） | `backend/services/rehearsal.py`、`backend/agents/nodes/review_gate.py` | `XHS_AUTO_APPROVE_REHEARSAL=1` 且 `AUTO_APPROVE_LOW_RISK` 开启时，`review_gate` 在自动放行前读取同一套排练证据；只有 `rehearsal_gate` 返回 `promote`（≥20 样本、≥95% 一致）才自动通过，否则退回人工 `interrupt` |
| Fail-safe | 同上 | DB 不可用/读取异常 → 不自动放行；不放行时 interrupt payload 带 `auto_approve_rehearsal`（含 `available/reason/paired/rehearsal`），人工能看到为什么被退回 |
| 默认边界 | 同上 | 两个开关未同时开启时行为与今天完全一致；门控只影响 `review_gate` 的自动通过分支，不改变风险分类、人工审核或发布门禁 |

门控不放宽任何安全边界：它只会把「原本会自动通过」的低风险草稿退回人工，不会把人工审核改成自动通过。

### 第 43 期：轮播卡片回退审计（可疑卡标记）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 卡片审计（#65） | `backend/services/card_rewind.py` | `XHS_CARD_REWIND=1` 时，对 `carousel_prompts`/`image_prompts` 每张卡跑合规词扫描，构造既有 `CardSample` 并调用 `detect_card_rewind`：命中违禁词或卡片文本为空 → 可疑卡，返回首个可疑位置与 `suspicious_cards` |
| 视觉方案标注 | `backend/agents/visual_designer.py` | 开启时写 `visual_plan.card_rewind`（`checked/cards/action/rewind_to/reason/suspicious_cards`）；只标记不删卡、不自动重生成、不阻断发布 |
| 边界 | 同上 | 关闭时 `visual_plan` 不新增 `card_rewind` 键；审计不发明每卡不确定性分数，entropy 固定 0，只让合规/空卡证据触发回退 |

运营或后续流水线可据 `suspicious_cards` 决定重生成哪一张；真正的重生成仍需显式动作，不会被审计自动触发。

### 第 44 期：工具失败恢复计划（失败后下一步做什么）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 能力映射 | `backend/services/tool_recovery.py` | 把运行时点号 capability 映射到 `REPLAN_ROUTES` 的 tool 名（`xhs.publish → xhs_publisher`、`xhs.dm_send → dm_handler`、`ripple.* → ripple_predict` 等），再调用既有 `plan_tool_recovery` |
| Gateway 接线 | `backend/tools/runtime/gateway.py` | `XHS_TOOL_RECOVERY=1` 时，最终失败（exception/timeout）把计划写入 `ToolResult.recovery`，trace 事件追加 `recovery_action` / `recovery_fallbacks`；有固定 fallback 的标 `replan`，无路由的标 `manual_review`，成功与 domain outcome 不携带计划 |
| 边界 | 同上 | 只给建议，不自动切换工具或重放副作用；关闭时 `ToolResult.recovery` 为空、事件键集合不变 |

失败结果从「只说明怎么坏」变成「说明下一步能做什么」；真正执行 fallback 仍由调用方决定。

### 第 45 期：台账成熟度看板（还差哪些 scheme）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 已接线清单 | `backend/services/maturity.py` | 维护 `LANDED_SEAMS`：只列「在 `LAYER_SCHEMES` 中且已有生产模块」的 scheme（#41/#53/#19/#83/#10/#49/#99/#46/#81/#30/#82/#32/#39/#43/#55/#56/#62/#97/#98），每条带所属 layer 与 owner 模块；未列出的仍视为纯契约 |
| 成熟度接口 | `backend/api/routes/system.py` | 新增 `GET /api/system/maturity`（需登录）：返回 landed/planned 数量、五层 scorecard、缺口、缺失模块检查与说明；只读，不改变任何工作流 |
| 诚实边界 | 同上 | 运行期质量指标中只有 `human_minutes` 已有数据源（第 63 期接入 `human_wait` 事件），其余（db reduction、cache hit、gui token saving 等）仍未接入；未测到的 gate 标 `measured=false` 而不是通过，也不会把未接线的 scheme 算作已落地 |

该看板回答「102 项里哪些已经有生产接缝、哪些还只是契约」，同时明确标注未测量项，避免把「有契约」误读成「已成熟」。

### 第 46 期：设置页台账成熟度面板（只读路线图）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 前端接口 | `frontend/src/api/system.ts` | 新增 `getMaturity()` 与 `MaturityReport` 类型，读取第 45 期的 `/api/system/maturity` |
| 设置页面板 | `frontend/src/components/settings/MaturityPanel.vue`、`frontend/src/views/Settings.vue` | 设置页新增「台账成熟度」标签（`/settings?tab=maturity`）：显示「已接线 19 / 计划 33」、整体比例、五层进度条、已接线 scheme（含 owner 模块）、未接线缺口（最多 12 个 + 余量），并固定标注「质量指标未测量」 |
| 只读边界 | 同上 | 无开关/输入/保存动作；不修改任何 scheme 或 env。缺口只展示，不自动创建实现任务 |

面板把「还差什么」变成设置页里的只读路线图；是否继续接线仍由人工决定。

### 第 47 期：Golden Suite 清单门（CI 防漂移）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 清单门 | `scripts/gates/golden_suite_manifest.py` | 调用既有 `build_golden_suite_manifest`，校验 50 个默认 case、唯一 id、8 个类别且每类 ≥6 条、必需 gate 键集合；结构漂移时退出码 1 |
| CI 接线 | `scripts/ci_local.py` | `gates` 作业新增 `golden-suite-manifest`，每次本地 CI parity 都跑；输出 `50 cases / 8 categories / 4 gates` |
| 边界 | 同上 | 只校验清单结构，不执行 50 个 case、不评价模型；它防的是「类别/门禁被静默删掉」，不是内容质量 |

Golden Suite 从「只有单测引用」变成每次 CI 都检查的资产；新增/删除 case 或 gate 会立刻暴露。

### 第 48 期：长文排版规划（标准模式 vs 长文分页）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 排版规划 | `backend/services/long_article.py` | `XHS_LONG_ARTICLE=1` 时，对最终正文调用既有 `plan_long_article`：≥800 字记 `long_article`，按 400 字分页并带 brief POI；短正文保持 standard |
| 评审出口 | `backend/api/routes/review.py` | `GET /api/review/pending/{thread_id}` 开启时新增 `long_article_plan`（mode/total_chars/sections/render_pages/poi） |
| 发布出口 | `backend/agents/nodes/publish_gate.py` | 开启时把同一计划放进 `publish_summary.long_article` 与状态 `long_article_plan`，人工确认时可见 |
| 边界 | 同上 | **只读规划**：发布仍使用全文，不改变实际发布路径；关闭时响应不新增键 |

规划只把「这篇会按几段渲染」提前告诉评审/发布，不自动拆分或改写正文。

### 第 49 期：oCPX 投流建议（数据不足就不建议）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 投流建议（#72） | `backend/services/boost_advisor.py` | `XHS_BOOST_ADVISOR=1` 时，只挑同时有 `ctr` 与 `dm_rate`（或 `dm_count/views`）的笔记；用账号自身 p80 CTR / p85（收藏+私信率）做基线，调用既有 `recommend_boost` 给出 target / max_bid_cap / reason |
| 数据门槛 | 同上 | 合格笔记 <5 时返回 `available=false`、`reason=insufficient_metrics`，不伪造基线或建议；没有 CTR/DM 指标的笔记直接跳过 |
| 出口 | `backend/api/routes/analytics.py` | `GET /api/analytics/creator-stats/{account_id}` 开启时新增 `boost_advisor`；关闭时响应不新增键 |
| 边界 | 同上 | 只读建议，不自动投流、不写预算；`max_bid_cap` 依赖 `lead_value/close_rate`，未提供时为 0，不猜测客单价 |

投流建议先要求「账号自己的数据够用」，再谈投哪篇；数据不足时明确不可用，而不是给一个看似确定的答案。

### 第 50 期：导入字段补齐（CTR / DM）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 字段归一 | `backend/services/creator_stats/normalize.py` | `normalize_note` 把常见的 `click_rate` / `click_through_rate` / `cover_click_rate` 归一为 `detail_metrics.ctr`，`message_count` / `private_message_count` / `dm_cnt` 归一为 `detail_metrics.dm_count`，`dm_rate` 保留；显式 `detail_metrics` 值优先 |
| 单位约定 | 同上 | 比率按 fraction 存储；导入值在 `(1, 100]` 视为百分比并除以 100，>100 或负数忽略，避免把 8% 当成 800% |
| 下游 | `backend/services/boost_advisor.py` | 第 49 期投流建议因此能直接读到归一后的 CTR/DM；没有字段的笔记仍被跳过 |

这一步只补数据入口，不改变任何发布/投流路径；它让「有数据才建议」从口号变成可用的导入链路。

### 第 51 期：排版指纹体检（去 AI 腔的确定性一层）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 排版体检（#109/#115） | `backend/services/surface_print.py` | `XHS_SURFACE_PRINT=1` 时统计 Markdown 残留（加粗/标题/代码围栏/引用/分隔线）、Unicode 长破折号密度、不可见空白，以及装饰性表情与小红书原生方括号表情（如 `[笑哭R]`）的占比 |
| 节奏体检 | 同上 | 段落数与空行间隔完全一致、且段长差 ≤10 字时标记 `uniform_rhythm`；只提示，不改写 |
| 评审出口 | `backend/api/routes/review.py` | `GET /api/review/pending/{thread_id}` 开启时新增 `surface_print`（markdown / punctuation / whitespace / emoji / issues / fingerprint） |
| 润色出口 | `backend/tools/content/de_ai_taste.py` | 开启时给 POLISH 追加排版约束，并对最终标题/正文/CTA 做确定性清洗：去 `**加粗**`、去 Markdown 结构、CJK 破折号改逗号、`...`/`…` 改中文省略号、清不可见空白；附 `surface_before` / `surface_after` / `surface_fingerprint_delta` |
| 边界 | 同上 | 只做排版层清洗，不改句子结构与事实；关闭时评审响应与润色输出不新增键 |

排版指纹是「零 API 成本」的一层：它拦不住编造的事实，但能先洗掉模型最统一的表面方言，再交给 PLAD 与人工审核。

### 第 52 期：工具证据完备性（空列表不再等于「没有」）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 证据描述（#111） | `backend/services/evidence_descriptor.py` | `XHS_EVIDENCE_DESCRIPTOR=1` 时生成 `delivered_count` / `total_exact_or_lower_bound` / `is_complete` / `snapshot_ts_utc`；列表默认 `is_complete=false`（工具页无法证明全量），单条 mapping 为完整 |
| 趋势采集 | `backend/agents/trend_scout.py` | `xhs.trending`、`competitor_analyzer`、`keyword_monitor` 的成功/失败/缺 scope 都写入 `trend_data.tool_evidence`；失败不再只剩一个被省略的 `hot_topics` |
| 策略提示 | `backend/agents/content_strategist.py` | 把这组证据追加到 user prompt，明确提示 `is_complete=false` 时禁止「全网只有这些」「仅此 N 条」一类绝对化结论 |
| 边界 | 同上 | 只记录与提示，不阻断工具调用；关闭时 `trend_data` 与 prompt 保持原样 |

证据描述不改变工具返回的数据，只把「这次拿到了几行、是不是全部」说清楚；空列表从此有失败、缺授权、真的为空三种可区分的说法。

### 第 53 期：发布后义务账本（把「记得去补」写下来）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 义务账本（#116） | `backend/services/obligations.py` | `XHS_OBLIGATION_LEDGER=1` 时，审批通过即生成 `pending_obligations`：置顶种子评论 T+1h、10 次互动快照 T+14d；商单额外加蒲公英报备回执 T+24h；每项带 `status` / `due_at` / `receipt` |
| 审批出口 | `backend/agents/nodes/publish_gate.py` | 评审中断 payload 新增 `obligations_preview`；确认后账本写入 `publish_confirmation.pending_obligations`；dry-run 与拒绝不记义务 |
| 发布出口 | `backend/agents/publisher.py` | 发布成功或结果未知时，把账本复制到 `publish_result.pending_obligations`，`/status` 可见；失败不复制 |
| 核销 | `settle_obligation` / `evaluate_ledger` | 只由显式回执核销（`fulfilled`）或人工豁免（`waived`）；到期未核销标记 `overdue` |
| 边界 | 同上 | 只记录，不自动发评论、不自动采快照、不自动投流；关闭时确认记录与发布结果不新增键 |

义务不是提醒，而是一张有到期时间、只能凭回执关闭的账：审批那一刻写下来，之后谁也不能假装它不存在。

### 第 54 期：工具裁剪显式占位（被藏起来的字段不再等于不存在）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 占位符（#114） | `backend/services/tool_budget.py` | `XHS_TOOL_BUDGET=trim` 时，mapping 投影若被保留契约丢弃字段，value 里新增 `_withheld: {keys, reason, recoverable}`；没有丢弃时不加键 |
| 可恢复性 | 同上 | `recoverable=true` 表示完整负载仍在 `ToolResult.full_value`，调用方可取回而不是重发一次有副作用的请求 |
| 边界 | 同上 | 只在 `trim` 模式生效；`off` / `report` 的 value 与默认部署逐字节不变；list / 标量仍只测不裁 |

裁剪本来是「少给模型看一点」，不是「告诉模型没有」。占位符让「被藏起来的字段」和「字段真的为空」在模型眼里第一次有了区别。

### 第 55 期：安全门清单补齐（守着的开关都要被看见）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 门禁清单扩容 | `backend/services/gate_inventory.py` | 补入完成图校验、长文规划、投流建议、卡片回退、排版体检、知识缺口、两跳反导流、代价弃权、工具恢复、证据完备、自动通过排练、发布后义务账本、主动私信总开关 13 个已接线的 opt-in 开关；清单从 17 项增至 30 项，`/api/system/safety-gates` 与设置页面板自动展示。`XHS_ABSTENTION_GATE` 归入 quality 分组（它重路由的是评估器「已 approved 但分数偏低」的窄带，不是私信） |
| 防漂移测试 | `tests/unit/services/test_gate_inventory.py` | AST 扫描 backend 所有模块级 `*_ENV = "XHS_*"` 常量，断言每个开关要么在 `GATE_SPECS` 中，要么在显式白名单里（API token、本机守卫的子开关/配置路径）；内联 `os.getenv` 读取不在扫描范围内——那批名字多是路径/上限/超时，让它们参与会变成噪音。安全开关约定写成 `*_ENV` 常量。另断言每个 `category` 都在设置页面板的 `CATEGORY_ORDER` 内——分组写错和漏登记一样会让门禁在界面上消失。以后新增门禁忘记登记会直接失败 |
| 分组不变 | 同上 | 仍按 publish / content / dm / memory / runtime / quality / security / governance 分组，只读布尔值，不返回任何开关值 |

安全边界最怕的不是「关着」，而是「写了但没人看得见」。这一期把最近 30 期的守卫全部纳入同一张清单，并用测试把「忘记登记」变成红灯。

### 第 55 期补记：成熟度台账与仓库卫生

| 收尾项 | 位置 | 行为 |
| --- | --- | --- |
| 成熟度补记（#49/#99） | `backend/services/maturity.py` | `#49`（事实链与改稿差异）与 `#99`（候诊室晋升）自第 23 期起就由 `backend/services/memory_chain.py` 提供生产接缝，却从未记入 `LANDED_SEAMS`；补记后「已接线」从 11 项变为 13 项，layer2 首次有落地项 |
| 清单再校准 | `backend/services/gate_inventory.py` | 主动私信总开关 `XHS_ALLOW_OUTBOUND_DM` 此前只在 `xhs_outreach_policy` 里内联读取，界面上不可见；改为模块级 `OUTBOUND_DM_ENV` 常量后，防漂移扫描自动覆盖。`XHS_ABSTENTION_GATE` 从 dm 改归 quality |
| 仓库卫生 | `.gitignore` | 删掉 11 个 2026-10-31 遗留的 ACL 损坏临时目录（`tmpprobe-*`、`.pytest-tmp*`、`.tmp-*`）——它们让每条 git 命令都打印 `could not open directory`；并加忽略规则防止复现 |

这两处都属于「有契约、有代码，但报表没跟上」：门禁看不见和没接线一样危险，成熟度少记和没落地一样误导。默认行为、发布路径与模型路由均未改动。

### 第 56 期：小账号记忆直扫（先扫描，再决定要不要索引）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 直扫排序（#110） | `backend/services/memory_scan.py` | `XHS_MEMORY_SCAN=1` 时，单个账号命名空间 ≤5000 条走 `asearch(query=None)` 线性扫描；查询用英文词 + 中文二元组打分，命中则按词面重叠排序 |
| 回落 | 同上 | 命名空间为空 → 直接返回 `[]`；>5000 条或查询与任何记忆无词面重叠 → 回落原向量检索（不做两套召回拼接） |
| 读路径 | `backend/memory/store.py` | 四个 `recall_*` 共用 `_recall`；`keywords` / `filter` 语义不变，扫描结果仍先过 `_keyword_filter` 再截断 |
| 边界 | 同上 | 只影响读取；不重嵌、不删除、不新建向量库。关闭时与原向量路径逐字节一致 |

RedMem-Store 的生产教训是「单账号小数据集扫描胜过图索引」；这一期先把它做成可开关的读路径，而不是再引入一个向量库。

### 第 57 期：发布重试的外部写入守卫（回放前先问幂等账本）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 重试守卫（#112） | `backend/services/rewind_guard.py` | `POST /publish-retry` 在起任务前读取持久幂等账本：`confirmed` / `published` / `success` 一律拒绝回放；`unknown` 未带 `force` 也拒绝，`force=true` 才放行；`prepared` / `failed` 不声称外部效果，正常重试 |
| 状态来源 | 同上 | 判断依据是 EffectLedger 记录（durable），不是可能过期的 `state.publish_result`；dry-run 直接跳过 |
| 出口 | `backend/api/routes/_wf_actions.py` | 被拒时返回 `status=skipped` + `reason` + `evidence(publish_id/status/post_id)`，不创建后台任务 |
| 边界 | 同上 | 只拦截「可能已发生外部写入」的重试；首次发布、失败重试、`unknown` 的 reconcile 路径不变 |

Airlock 的教训是「回滚跨过外部写会把副作用重放一遍」；这里没有通用 time-travel，但 `publish-retry` 是唯一的重放面，守卫就装在那里。

### 第 58 期：合成博主的真实受众校准（先有 14 篇真数据，再谈淘汰）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 校准（#118） | `backend/services/audience_calibration.py` | `XHS_AUDIENCE_CALIBRATION=1` 时读取账号已导入的真实笔记；≥14 篇有浏览量的样本才 `calibrated=true`，并给出真实互动率 p25/p50/p75；不足则 `calibrated=false` + `insufficient_history` |
| 候选标注 | `backend/agents/blogger_scout.py` | 每个 mock 候选始终 `synthetic=true`；有足够历史标 `mock_calibrated`，否则 `mock_uncalibrated`；结果附 `blogger_calibration` |
| 读面 | `backend/state/schema.py`、`backend/api/routes/blogger.py` | `blogger_calibration` 进入 RuntimeState，`GET /blogger-pending/{thread_id}` 返回只读报告 |
| 边界 | 同上 | 只读标注，不排序、不删除候选；关闭时 `blogger_candidates` 形状不变，也不读数据库 |

MarketingSynth 的结论是合成受众必须先被真实人群校准才能用于创意预筛；这一期把「够不够 14 篇」写成确定性门禁，而不是让模型自己感觉。

### 第 59 期：跨期摊销追问（一次只问最值得复用的）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 摊销筛选（#98） | `backend/services/amortized_questions.py` | `XHS_AMORTIZED_QUESTIONS=1` 时，按「未来 4 次任务可复用」的摊销价值排序商单澄清问题：受众 / 风格 / 预算 / 内容方向等高复用字段优先，最多保留 2 个 |
| 兜底 | 同上 | 若全部问题都是一次性（如具体拍摄日期），仍保留 1 个最高价值问题，不把澄清变成空；被筛掉的数量写入 `deferred_question_count` |
| 出口 | `backend/agents/brief_analyzer.py` | `brief_clarification.questions` 保持原顺序，只做筛选；`resolved` 标志不变 |
| 边界 | 同上 | 关闭时问题列表、顺序与键集完全不变；不调用模型、不改 brief 解析结果 |

APA 的实证是「把每个未知偏好都问一遍，净效用甚至低于不问」；这一期只保留那些会在下周、下个月继续被复用的答案。

### 第 60 期：记忆的复合线索二次召回（一次不够，再借已知找未知）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 二次召回（#93） | `backend/services/re_mind.py` | `XHS_REMIND=1` 时，第一页未满额就用已召回条目的词面做复合线索（中文二元 / 英文词，最多 6 个新词），向同一命名空间再检索一次 |
| 合并 | 同上 | 按稳定 key 去重，第一页顺序优先，结果不超过请求 `limit`；只多一跳，不递归、不调用模型 |
| 失败边界 | `backend/context/retrieval.py` | 第二跳失败只保留第一页，不把部分召回标成 degraded；第一页失败仍按原 `DEGRADED` 路径 |
| 边界 | 同上 | 关闭时召回保持单遍行为；不新建索引、不重嵌 |

ReMind 的观察是「关键记忆常常只有先召回另一条之后才显出相关性」；这一期用一次有界跳转补上这条线索，而不是把 Top-K 无限加大。

### 第 61 期：升级台账覆盖审计（哪些已接线、哪些无接缝）

| 收口项 | 位置 | 结论 |
| --- | --- | --- |
| 118 项台账核对 | [`docs/ledger-coverage.md`](./docs/ledger-coverage.md) | 红队总审 18 项 Tier 1：17 项有生产接缝与测试，#85 因没有压缩管线而无接缝 |
| 后续 Tier 1 增量 | 同上 | #109–#118 中 8/10 已接线；#113 无外部 MCP 消费方；#117 因缺少容器运行时验证而暂缓 |
| 规模门控 | 同上 | Tier 3 按台账自身的「累计笔记 ≥150 篇或私信 ≥500 组」门槛留待真实数据达标 |
| 验证基线 | 同上 | 截至第 72 期：后端 6398 passed / 14 skipped，前端 868 passed，`ci_local` 五项 gates 全 PASS |

这份审计把「已经做完」「没有接缝」「按规则留到以后」分开写清楚；它不把契约当实现，也不把默认关闭的开关算作默认行为改变。

### 第 62 期：成熟度台账复核（用生产导入而不是文档承诺作证据）

第 55 期补记只是把「想起来的两项」补上，没有回答「还有多少项其实已经接了」。这一期把判定标准从「文档里写过已接」换成**可检查的证据**：某个契约函数必须被生产代码（`backend/agents`、`backend/tools`、`backend/api`、`backend/db`、`backend/services` 的非契约模块）真实导入并调用，才算一个生产接缝。

| 复核项 | 位置 | 证据 |
| --- | --- | --- |
| #19 草稿 CAS 与互动快照 | `backend/api/routes/free.py` | 发布后 `build_analytics_snapshot` 逐次追加 `DraftAnalyticsSnapshot`，`db/draft_analytics.py` 负责持久化 |
| #10 稳定上下文前缀 | `backend/agents/copywriter.py` | `XHS_CONTEXT_CACHE_BREAKPOINT=1` 时走 `render_with_cache_breakpoint()`，`render()` 本体不变 |
| #30 SWA 冻结前缀 + 尾部锚点 | `backend/agents/copywriter.py` | 直接调用 `build_swa_sandwich` 生成系统提示 |
| #32 SAIM 场景权重 | `backend/agents/evaluator.py` | 调用 `score_scenario` 并输出 `scenario_scores`（是否阻断仍由 `XHS_SAIM_ENFORCEMENT` 决定） |
| #82 工具异常重规划 | `backend/services/tool_recovery.py` | Tool Gateway 失败路径调用 `plan_tool_recovery`（开关 `XHS_TOOL_RECOVERY`） |

清单因此从 13 项增至 **18 / 33**：layer1 3 项、layer2 3 项、layer3 4 项、layer4 1 项、layer5 7 项。新增两条守卫：

- `test_every_seam_module_is_imported_by_production_code`：登记的模块必须真的被生产代码导入——把「写进清单」和「真接线」绑在同一个断言上
- `test_landed_by_layer_groups_in_order`：分层与顺序钉住，避免整行被误删

仍未接线的 15 项按**卡点**分四类（均**未**改动默认行为）：

| 卡点 | scheme | 判断依据 |
| --- | --- | --- |
| 策略禁止 | #25 能力路由 | 仓库策略是所有 LLM 出网统一经 magpie、不按任务切厂商；接线会与 `CLAUDE.md` 的模型路由约束直接冲突，属于「故意不接」而不是「待办」 |
| 缺输入面 | #57 UI 轨迹回放、#95 失败上下文隔离 | 契约要求 UI 轨迹或 fork 上下文，仓库今天没有对应采集点；先接线等于先造数据源 |
| 需新存储或改装配顺序 | #51 异构 Harness、#85 压缩后重锚、#93 复合线索召回、#100 EvoMemState | 需要新增持久化字段或调整上下文装配顺序，影响面大于一个布尔判定 |
| 需线上分布或拟合样本 | #1、#3、#5、#75 跨度信用分配、#76 pCVR、#79 因果估计、#91 PEARL | 依赖账号历史分布、线上指标或训练样本，冷启动期给不出可信结果；#91 在台账里本身就有「≥150 篇笔记或 ≥500 组入站私信」的规模门槛 |

其中 #1/#3/#5 的台账编号在仓库内没有可核对的名称（只出现在 `LAYER_SCHEMES` 的分层里），接线前需要先从台账原文补回定义，而不是按编号猜。

### 第 63 期：门禁开始有数字（先只测能测的那一个）

台账成熟度此前一直停在「全部未测量」——诚实，但永远不动。这一期找出唯一一个今天就有数据源的门禁，把它变成真实数字，其余继续留空。

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 测量函数 | `backend/services/maturity_metrics.py` | 取最近 `human_wait` 事件的 `wait_seconds` 中位数，换算成分钟；**丢弃 0 秒样本**——`record_human_wait` 找不到 `entered_at` 时会写 0，把它当成「人类秒批」会把中位数拽向 0。无样本返回 `None`，不返回 0 |
| 未测量可区分 | `backend/services/supervision_contracts.py` | `LayerGateResult` 新增 `measured`：缺指标时不再伪装成 `value=0.0, passed=False`，而是 `measured=false`。`value` 仍保留 0.0 只为形状兼容 |
| 报告 | `backend/services/maturity.py` | `build_maturity_report(metrics=...)` 新增 `gates_total` 与 `measured_gates`（layer/metric/value/passed）；`gates_measured` 仅在全部门禁都有数时为 true |
| 接口 | `backend/api/routes/system.py` | `GET /api/system/maturity` 异步读取可测指标后传入报告；读失败降级为空（gate 保持未测量），不把页面打成 500 |
| 前端 | `frontend/src/components/settings/MaturityPanel.vue` | 有测量值时显示「已测量 N / M 门禁」与逐项达标状态（文字 + `data-passed`，不只靠颜色）；无测量值时保留原提示 |
| 边界 | 同上 | 只接 `human_minutes`。`db_size_reduction` 需要存储快照、`cache_hit_ratio` 需要 provider 用量、`gui_token_saving` 需要 GUI 流量、`detection_delay`/`pass_power_k` 需要带标注的事件数据——这些一律不做近似，宁可标「未测量」 |

人工等待分钟是这个仓库第一个**有数的**质量门禁；它的用途不是证明「通过」，而是把「人工审核到底贵不贵」从形容词变成一个可观测的数字。

### 第 64 期：工作区快照（把「当前在做什么」变成有边界的读面）

台账第 14 期的 #83 契约（`WorkspaceState` + `build_bounded_context`）一直没接线，原因很实在：没人负责「把工作流状态投影成这个形状」。这一期补上投影本身，并用只读接口作为生产接缝——不写回、不进 prompt、不改变任何节点行为。

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 投影 | `backend/services/workspace_snapshot.py` | `snapshot_from_values(values)` 填充契约五个字段：草稿 id（`draft_id` → `content_plan.version_id` → `content_hash` 逐级回退）、约束（`evaluation_result.revision_hints`，去重后最多 5 条）、待办（`pending_obligations.items` 的 label 与截止时间，最多 5 条）、竞品摘要（`trend_data.competitors` 标题最多 3 条，缺失时回退 `competitor_analysis` 前 300 字）、最近 6 轮对话（每条截断 200 字） |
| 预算 | `resilience_contracts.build_bounded_context` | 复用契约自带的字符预算（默认 4000）：超预算时从最旧的轮次开始丢弃，报告里返回 `counts.truncated`，不静默截断内容 |
| 接口 | `backend/api/routes/workflow.py`、`_wf_application.py` | `GET /api/workflow/workspace/{thread_id}`（需登录 + 归属校验）：返回渲染后的 Markdown、保留的对话轮次和计数；checkpoint 为空返回 404，线程 id 为空返回校验错误 |
| 边界 | 同上 | 只读：不写 checkpoint、不改状态、不注入任何 prompt。字段缺失一律留空（失败的线程也要能看），不抛异常 |

这个读面的价值在长线程：以前要看「这篇草稿被什么东西约束着、还欠哪些发布后动作」，只能把整个 checkpoint 倒出来；现在是一个有字符上限、字段来源明确的快照。清单随之从 18 项增至 **19 / 33**。

### 第 66 期：事实链推理态（哪些规则还有效）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 推理态（#100） | `backend/services/memory_chain.py` | `XHS_EVO_MEMORY=1` 时，把事实链编译成「激活 / 屏蔽 / 关联」三段：被后续版本 `supersedes` 的旧事实进入屏蔽，当前叶节点进入激活 |
| 读面 | `backend/memory/hy/recall.py` | hy-memory 画像召回后，把推理态附在第一条事实正文后；零 LLM、只读，不改写任何事实 |
| 边界 | 同上 | 关闭时画像正文逐字节不变，也不读取事实链；无记录时不加任何文本 |

事实链本来知道哪条规则被替换了，但 prompt 里只有一串并列事实；这一期把「旧规则已失效」也一起交给模型。

### 第 67 期：成熟度映射纠偏（把证据挂回正确的台账项）

| 台账项 | 正确模块 | 修正前 |
| --- | --- | --- |
| #43 本机访问守卫 | `backend.api.local_guard` | 误挂到 `dm_two_hop`（那是 #44 的接缝） |
| #98 跨期摊销追问 | `backend.services.amortized_questions` | 误挂到 `gap_hints`（那是 #101 的接缝） |

成熟度清单里的每一行都是一条「已接线」声明；模块挂错和没接线一样会误导。新增回归测试钉住这两条映射，避免后续重排时再次漂移。

### 第 68 期：分层搜索意图（先判意图，再定结构）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 意图分类（#103） | `backend/services/intent_flow.py` | `XHS_INTENT_FLOW=1` 时，用确定性关键词把选题判成决策对比 / 路线清单 / 避坑排雷 / 价格透明 / 体验故事五类之一；无命中归 `general`，不硬套结构 |
| 策略出口 | `backend/agents/content_strategist.py` | planner 的 user prompt 追加对应结构指令；`content_plan` 新增 `intent_branch`，供下游读取 |
| 文案出口 | `backend/agents/copywriter.py` | trend 模式的 user prompt 追加同一意图指令；brief 模式不读该字段 |
| 边界 | 同上 | 关闭时 prompt 与 plan 形状不变；不调用模型、不改选题与文案内容 |

IntentFlow 的结论是「单一相关性分数不如按意图重排」；这一期先把意图分支显式写进 planner 与 copywriter，而不是让模型自己猜读者想要对比、清单还是避坑。

### 第 69 期：记忆原文下钻（条款有矛盾时能回看原文）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 原文引用（#107） | `backend/services/memory_chain.py` | `FactRecord` 新增 `raw_artifact_ref`；`record_observation` 写入时携带，`current_facts` 读面保留 |
| 生产者 | `backend/agents/analyst.py` | 从 `state` 的 `copy_content` artifact 引用取 `raw_artifact_ref`，随洞察写入事实链 |
| 读面 | `backend/api/routes/workflow.py`、`_wf_application.py` | `GET /api/workflow/artifacts/{thread_id}?ref=...`：需登录 + 归属校验，只读返回 artifact 正文；ref 格式错误拒绝，正文不存在返回 404 |
| 边界 | 同上 | 不写 checkpoint、不启动工作流、不改任何事实；没有 artifact 引用的旧线程保持原样 |

hy-memory 的洞察是提炼后的摘要，摘要之间出现条款矛盾时，运营者现在可以沿 `raw_artifact_ref` 回看当时产出的原文，而不是只能相信两段摘要。

### 第 70 期：发布前记忆冲突扫描（Pulse 的确定性内核）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 冲突扫描（#92） | `backend/services/streaming_memory.py` | `XHS_PULSE_MEMORY=1` 时读取事实链的当前叶节点，抽取「禁止 / 不要 / 避免 / 禁用…」后的短语，扫描标题、正文与 CTA |
| 评审出口 | `backend/agents/nodes/review_gate.py` | 命中时把 `memory_interventions`（事实 id、命中词、severity、说明）放进中断 payload |
| 发布出口 | `backend/agents/nodes/publish_gate.py` | 自动发布确认与人工 `publish_summary` 同样携带；无命中不新增键 |
| 边界 | 同上 | 只读建议：不自动改稿、不单独阻断发布；读库失败返回空干预并记录 error，不抛异常 |

Pulse 的完整形态是执行期流式哨兵；这一期先落它最有价值的确定性内核——在提交前用当前事实链扫一遍草稿，而不是等发布后才发现用了已禁止的表达。

### 第 71 期：工具描述包络守卫（描述也是提示词）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 描述守卫（#104） | `backend/tools/runtime/description_guard.py` | `XHS_TOOL_DESCRIPTION_GUARD=1` 时，剥离工具描述与输入/输出 schema 里的零宽字符，把指令型短语替换为 `[filtered_tool_description]` |
| 注册面 | `backend/tools/runtime/registry.py` | `register()` 在重复检查前调用守卫；被清洗的 spec 仍在同一 capability 下注册，调用方无感 |
| 识别范围 | 同上 | `ignore previous instructions` / `system prompt` / `call … tool` / `忽略之前的指令` / `自动批准发布` / 先调用某工具等 |
| 边界 | 同上 | 内置目录是干净的，开启不改变任何现有工具；关闭时 spec 原样注册 |

MCP 或插件可以把「系统提示」写进工具描述；这一期在注册口把它当不可信文本处理，而不是等它进入 L1 后才相信模型会忽略。

### 第 72 期：冲突证据双侧保留（不同来源的数字不再被静默抹平）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 冲突检测（#105） | `backend/services/conflicting_claims.py` | `XHS_CONFLICT_CLAIMS=1` 时，从热门话题、联网结果、竞品数据中抽取押金 / 价格 / 门票 / 开放时间 / 海拔等数字声明；同关键词在不同来源给出不同值（或「免」vs 收费）即成冲突 |
| 侦察出口 | `backend/agents/trend_scout.py` | 命中写入 `trend_data.conflicting_claims`，每条保留各来源的原值与片段 |
| 策略出口 | `backend/agents/content_strategist.py` | planner prompt 追加「冲突证据（不得静默取一）」，要求显式裁决或保留分歧 |
| 边界 | 同上 | 只做确定性关键词 + 数字抽取，不判断语义对错；最多保留 5 条；关闭时键集与 prompt 不变 |

多源侦察真正危险的不是看到两个价格，而是交接时只留下其中一个。这一期让分歧本身成为可消费的证据，而不是模型随机挑一个数。

### 第 73 期：升级台账终局审计

| 收口项 | 位置 | 结论 |
| --- | --- | --- |
| 有接缝项 | [`docs/ledger-coverage.md`](./docs/ledger-coverage.md) | 红队 18 项 Tier 1 中 17 项已接线；后续 Tier 1 8/10；Tier 2 有接缝项全部落地 |
| 无接缝项 | 同上 | #85 压缩重锚、#113 MCP 摘要钉扎、#89 评论区心智、#95 决策分叉隔离、#96 本地指令记忆、#64 视觉记忆、#70 多模态深搜、#108 双 ID 回调：仓库没有对应运行时，现在实现会是死代码 |
| 暂缓 / 规模门控 | 同上 | #117 缺容器运行时验证；#63 / #106 与 Tier 3 按 150 篇 / 500 组私信门槛保留 |
| 验证基线 | 同上 | 后端 6398 passed / 14 skipped，前端 868 passed，`ci_local` 五项 gates 全 PASS |

这份终局审计把「还没做」和「现在做不了 / 按规则不该做」分开写清楚；此后不再把无接缝项当作待办。

### 第 74 期：评审页显示记忆冲突（把 #92 的建议送到人眼前）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 待审读面 | `backend/api/routes/review.py` | `GET /api/review/pending/{thread_id}` 在开关打开且命中时返回 `memory_interventions`（只读） |
| 前端 | `frontend/src/views/Review.vue` | 审核卡片在文案预览旁展示命中表达与对应事实，并注明不会自动改写或阻断发布 |
| 类型与文案 | `frontend/src/types/review.ts`、locales | 中英文案同步，i18n 2472 keys |
| 边界 | 同上 | 关闭开关时不新增字段；前端无命中不渲染；不改变审核提交逻辑 |

#70 把冲突扫描放进了 gate 的 interrupt payload；这一期把它接到审核页实际读取的 pending 接口，让只读建议真正可见。

### 第 75 期：评审页显示来源冲突证据

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 待审读面 | `backend/api/routes/review.py` | `GET /api/review/pending/{thread_id}` 透传 `trend_data.conflicting_claims` |
| 前端 | `frontend/src/views/Review.vue` | 在冲突提示旁列出每个关键词的各来源取值，提醒人工裁决或保留分歧 |
| 类型与文案 | `frontend/src/types/review.ts`、locales | 中英文案同步，i18n 2474 keys |
| 边界 | 同上 | 没有冲突时不新增字段；不自动选择来源、不改写文案 |

#72 的冲突证据原本只进入 planner prompt；这一期让审核者也能看到「哪个关键词、来源 A 说多少、来源 B 说多少」。

### 第 76 期：评审页显示排版指纹体检

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 前端组件 | `frontend/src/components/ReviewSurfacePrint.vue` | 只读展示 `surface_print.issues`（Markdown 残留、破折号等）与指纹值；开关关闭或没有问题时完全不渲染 |
| 审核页 | `frontend/src/views/Review.vue` | 在知识缺口与冲突提示旁挂载该组件 |
| 类型与文案 | `frontend/src/types/review.ts`、locales | 中英文案同步，i18n 2477 keys |
| 边界 | 同上 | 不自动改写文案；纯展示 |

#109/#115 的体检结果原本只在 pending 接口里，现在审核者能在文案旁直接看到。

### 第 77 期：评审页显示长文排版规划

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 前端组件 | `frontend/src/components/ReviewLongArticle.vue` | 只读展示 `long_article_plan` 的模式、字数、渲染页数、地点与分段；开关关闭或无规划时不渲染 |
| 审核页 | `frontend/src/views/Review.vue` | 在排版指纹面板旁挂载 |
| 类型与文案 | `frontend/src/types/review.ts`、locales | 中英文案同步，i18n 2484 keys |
| 边界 | 同上 | 不改变文案正文与发布规划；纯展示 |

#40 的长文规划原本只回给调用方，现在审核者在通过前能看到发布器将如何分段与分页。

### 第 78 期：评审页显示工作区快照

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 待审读面 | `backend/api/routes/review.py` | `GET /api/review/pending/{thread_id}` 附带 `workspace_snapshot`（约束、待办、最近对话与字符预算计数） |
| 前端组件 | `frontend/src/components/ReviewWorkspaceSnapshot.vue` | 折叠面板展示有界快照；无快照或为空时不渲染 |
| 类型与文案 | `frontend/src/types/review.ts`、locales | 中英文案同步，i18n 2490 keys |
| 边界 | 同上 | 只读：不写 checkpoint、不改状态、不进 prompt |

#83 的工作区快照此前只有独立接口；这一期把它放进审核页，长线程的约束、待办与最近对话可以直接在通过前核对。

### 第 79 期：评审提示拆成独立组件（补上组件测试）

| 收口项 | 位置 | 行为 |
| --- | --- | --- |
| 记忆冲突组件 | `frontend/src/components/ReviewMemoryInterventions.vue` | 把 #92 的行内提示块抽成独立只读组件，行为不变 |
| 来源冲突组件 | `frontend/src/components/ReviewConflictingClaims.vue` | 把 #105 的行内提示块抽成独立只读组件，行为不变 |
| 测试 | `frontend/tests/components/` | 两个组件各覆盖「无数据隐藏 / 渲染内容 / 无控件」 |
| 边界 | 同上 | 纯重构：Review.vue 只保留挂载，不改文案与交互 |

之前的两个提示块只有页面级间接覆盖；拆成组件后，未命中时是否渲染、是否只读都有独立断言。

### 第 80 期：评审页显示搜索意图分支

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 前端组件 | `frontend/src/components/ReviewIntentBranch.vue` | 只读徽标展示 `content_plan.intent_branch`；`general` 或缺省时不渲染，未知分支回退显示原值 |
| 审核页 | `frontend/src/views/Review.vue` | 挂载该徽标，便于审核者理解当前内容结构 |
| 类型与文案 | `frontend/src/types/workflow.ts`、locales | 中英文案同步，i18n 2497 keys |
| 边界 | 同上 | 不改内容规划；纯展示 |

#103 的意图分支原本只进入 planner/copywriter prompt；这一期让审核者也能看到策略层为这篇内容选了哪种结构。

### 第 81 期：评审页显示内容策略

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 前端组件 | `frontend/src/components/ReviewContentPlan.vue` | 只读展示 `content_plan` 的选题、角度、目标受众与关键点；没有选题时不渲染 |
| 审核页 | `frontend/src/views/Review.vue` | 在搜索意图徽标旁挂载 |
| 类型与文案 | `frontend/src/locales/zh-CN.json`、`en.json` | 中英文案同步，i18n 2502 keys |
| 边界 | 同上 | 不修改规划；纯展示 |

审核页此前只显示文案与视觉，策略层的选题/角度/关键点需要切回其他页面才能看到；现在通过前可直接核对。

### 第 82 期：事实链只读接口（不加载 checkpoint 也能核对规则）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 读面 | `backend/api/routes/memory.py` | `GET /api/memory/facts/{account_id}`：需登录 + 账号归属校验，返回当前叶事实、`raw_artifact_ref` 与激活/屏蔽推理态；`include_history=1` 时附带完整历史 |
| 归属 | `backend/api/app.py` | 新路由挂到 `/api/memory` |
| 边界 | 同上 | 只读：不写事实链、不启动工作流；无 store 时返回空链 |

#100 的推理态此前只附在 hy-memory 召回里；#107 的原文引用也只藏在 FactRecord 中。这一期让运维可以直接按账号核对「哪些规则仍有效、每条的原文在哪」。

### 第 83 期：原文引用补线程归属（让下钻真正可达）

| 收口项 | 位置 | 行为 |
| --- | --- | --- |
| 线程归属 | `backend/services/memory_chain.py` | `FactRecord` 增加 `raw_artifact_thread_id`；随创建/维持/纠错/持久化全程保留 |
| 生产者 | `backend/agents/analyst.py` | 从 `state.session_id`（回退 `thread_id`）取线程归属，与 `raw_artifact_ref` 一起写入 |
| 读面 | `GET /api/memory/facts/{account_id}` | 当前事实同时返回 ref 与 thread id；调用方再带 thread 调 `/api/workflow/artifacts/{thread_id}?ref=...` 即可读到原文 |
| 边界 | 同上 | 只补元数据；旧事实缺该字段时为空字符串，不报错 |

上一期的原文引用只有 `artifact://kind/id`，而 artifact 存储按线程分命名空间——没有 thread id 就读不到原文。这一期把归属补齐，1 跳下钻才真正成立。

### 第 84 期：评审页显示事实链记忆

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| API 客户端 | `frontend/src/api/memory.ts` | `getMemoryFacts(accountId)` 调 `/api/memory/facts/{account_id}` |
| 前端组件 | `frontend/src/components/ReviewMemoryFacts.vue` | 折叠面板展示当前叶事实文本与已屏蔽数量；无账号/无事实/请求失败时不渲染 |
| 审核页 | `frontend/src/views/Review.vue` | 按 `account_id` 挂载该面板 |
| 类型与文案 | `frontend/src/types/memory.ts`、locales | 中英文案同步，i18n 2506 keys |

#82/#83 的事实链读面进入了审核页：审核者可以直接看到这个账号学到的事实与失效的旧版本。

### 第 85 期：从事实链查看原文

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 前端 API | `frontend/src/api/workflow.ts` | 新增 `getWorkflowArtifact(threadId, ref)` 调 `/api/workflow/artifacts/{thread_id}` |
| 组件 | `frontend/src/components/ReviewMemoryFacts.vue` | 每条事实在带 `raw_artifact_ref` + `raw_artifact_thread_id` 时出现「查看原文」；点击按线程读取 artifact 并展示，再点收起 |
| 文案 | locales | 中英文案同步，i18n 2509 keys |
| 边界 | 同上 | 只读：不写事实链、不改 workflow；读取失败显示错误提示 |

#84 只能看到事实摘要；这一期把 #107 的 1 跳下钻接到界面上，审核者可以按事实里的 thread id 与 ref 回看原始 artifact。

### 第 86 期：显示已屏蔽的旧规则文本

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| API 客户端 | `frontend/src/api/memory.ts` | `getMemoryFacts(accountId, includeHistory)` 透传 `include_history=1` |
| 前端组件 | `frontend/src/components/ReviewMemoryFacts.vue` | 事实面板按推理态的 `masked` id 从历史里取旧事实文本，以删除线展示；无历史/无命中时不渲染 |
| 类型与文案 | `frontend/src/types/memory.ts`、locales | 中英文案同步，i18n 2510 keys |
| 边界 | 同上 | 只读；旧事实只用于展示，不参与激活 |

之前只显示「已屏蔽 N 条」却看不到被屏蔽的旧规则；这一期补上历史查询，审核者能看到具体失效的旧版本。

### 第 87 期：事实条目的来源与证据数

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 读面字段 | `backend/services/recovery_contracts.py` | 当前事实补齐 `kind` / `source` / `created_at` / `evidence_count` |
| 前端 | `frontend/src/components/ReviewMemoryFacts.vue` | 每条事实下方显示来源与证据数 |
| 类型与文案 | `frontend/src/types/memory.ts`、locales | 中英文案同步，i18n 2512 keys |
| 边界 | 同上 | 只读；不改变事实链本身 |

事实面板原来只有文本；这一期把来源与证据数带出来，审核者能判断一条规则是单次观察还是多次印证。

### 第 88 期：知识缺口提示展示参考来源

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 组件 | `frontend/src/components/ReviewGapHints.vue` | 按 `gap.reason:gap.span` 匹配 `highlights` 的 cards，展示标题与片段；仅 `http(s)` 来源渲染外链并带 `noopener noreferrer` |
| 文案 | locales | 中英文案同步，i18n 2513 keys |
| 边界 | 同上 | 只读；不自动取证、不改写文案；非 http(s) 链接降级为纯文本 |

#101 的 gap hints 原本只显示「缺什么」；这一期把已有的来源卡片也展示出来，审核者能直接看到依据。

### 第 89 期：评审页版本历史与当前版本对比

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 前端组件 | `frontend/src/components/ReviewVersionHistory.vue` | 展开历史版本，查看标题/正文，并与当前 `copy_content` 的标题/正文并排对比；复用已有的对比文案 |
| 审核页 | `frontend/src/views/Review.vue` | 替换原先只显示数量、却误触结构化反馈开关的按钮 |
| 边界 | 同上 | 只读；不切换版本、不提交审核 |

版本历史此前只有「N 个历史版本」计数，点击还会误切换结构化反馈面板；这一期把它换成真正的可展开版本列表与当前版本对比。

### 第 90 期：版本对比高亮与复制历史版本

| 收口项 | 位置 | 行为 |
| --- | --- | --- |
| 差异高亮 | `frontend/src/components/ReviewVersionHistory.vue` | 与当前不同的标题/正文单元格加琥珀色底，便于定位改动 |
| 复制版本 | 同上 | 每个历史版本有「复制此版本」按钮，把标题、正文、标签写入剪贴板，并显示「已复制」 |
| 文案 | locales | 复用已有版本对比文案，未新增 i18n key |
| 边界 | 同上 | 不切换版本、不提交审核；剪贴板不可用或拒绝时不报错 |

### 第 91 期：版本元数据与标签对比

| 收口项 | 位置 | 行为 |
| --- | --- | --- |
| 元数据 | `frontend/src/components/ReviewVersionHistory.vue` | 版本卡片展示 `version_type` 与 `created_at` |
| 标签对比 | 同上 | 并排对比历史版本与当前的 hashtags，差异同样加琥珀底 |
| 文案 | locales | 新增 `hashtagLabel`，中英文案同步，i18n 2514 keys |
| 边界 | 同上 | 只读展示；复制行为不变 |

### 第 92 期：内容策略补建议时机与标签

| 收口项 | 位置 | 行为 |
| --- | --- | --- |
| 前端组件 | `frontend/src/components/ReviewContentPlan.vue` | 有值时展示 `suggested_timing` 与 `hashtags`；缺失时不占行 |
| 文案 | locales | 新增 `timing` / `hashtags`，中英文案同步，i18n 2516 keys |
| 边界 | 同上 | 只读展示；不修改规划 |

### 第 93 期：评审页显示工具证据交付情况

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 待审读面 | `backend/api/routes/review.py` | `GET /api/review/pending/{thread_id}` 透传 `trend_data.tool_evidence` |
| 前端组件 | `frontend/src/components/ReviewToolEvidence.vue` | 折叠展示每个工具的 status、交付/总量、是否完整与失败原因；无证据时不渲染 |
| 类型与文案 | `frontend/src/types/review.ts`、locales | 中英文案同步，i18n 2520 keys |
| 边界 | 同上 | 只读；不补抓、不改写证据 |

#111 的工具证据此前只进入 planner prompt；现在审核者能直接看到「5/10、不完整」，避免把一页结果当成全量。

### 第 94 期：仪表盘显示工作区快照

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| API 客户端 | `frontend/src/api/workflow.ts` | 新增 `getWorkflowWorkspace(threadId)` 调 `/api/workflow/workspace/{thread_id}` |
| 前端组件 | `frontend/src/components/WorkflowWorkspacePanel.vue` | 按当前线程取有界快照并复用 `ReviewWorkspaceSnapshot`；无线程或加载失败时不渲染 |
| 仪表盘 | `frontend/src/views/Dashboard.vue` | 在内容卡片旁挂载，长线程可随时查看约束、待办与最近对话 |
| 边界 | 同上 | 只读；不写 checkpoint、不启动工作流 |

### 第 95 期：阶段化回忆预算（Mosaic 的确定性内核）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 预算策略 | `backend/services/mosaic_budget.py` | `XHS_MOSAIC_BUDGET=1` 时按 `RunContext.phase` 给可裁剪的 L4/L5 回忆条目录入 token 上限（planning 900、creating 700、reviewing 400 等，未知阶段 400） |
| 编译器出口 | `backend/context/compiler.py` | 仅当调用方未传 `budget` 且 `HarnessPolicy.context_budget` 返回 `None` 时启用；显式预算与策略预算始终优先 |
| 边界 | 同上 | L0-L3 静态前缀不裁剪；关闭时与无预算路径逐字节一致；不依赖会话效用标签、不训练 |
| 环境登记 | `.env.example`、deploy、门禁白名单 | 新增 `XHS_MOSAIC_BUDGET` |

Mosaic 的完整形态会从结果数据学习每类会话的记忆效用；这一期只落地不依赖标签的阶段预算，先把「审核时不需要整份研究上下文」变成可开关的确定性约束。

### 第 96 期：博主候选展示真实受众校准

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 状态类型 | `frontend/src/types/workflow.ts` | `BloggerProfile` 增加 `synthetic` / `calibration`；状态响应增加 `blogger_calibration` |
| 选择面板 | `frontend/src/components/dashboard/BloggerSelectionPanel.vue` | 开关打开时展示真实样本数、互动率 P25/P50/P75 或「不足 14 篇」提示；候选标注「合成候选 / 已校准 / 未校准」 |
| 文案 | locales | 新增中英文案，i18n 2526 keys |
| 边界 | 同上 | 只读标注；不排序、不删除候选、不把合成候选显示成真实博主 |

#118 的校准报告此前只回给 API；这一期让选择博主的人直接看到候选是合成的、是否经过真人群校准，以及基线分布。

### 第 97 期：原文下钻与复制版本的竞态加固

| 收口项 | 位置 | 行为 |
| --- | --- | --- |
| 原文下钻 | `frontend/src/components/ReviewMemoryFacts.vue` | 切换事实时旧请求的响应/错误/loading 不再覆盖新事实的展示；折叠时立即结束 loading |
| 复制版本 | `frontend/src/components/ReviewVersionHistory.vue` | `navigator.clipboard.writeText` 不可用时不伪报「已复制」，写失败也不伪报 |
| 测试 | 两个组件 spec | 新增「切换事实后旧响应不覆盖」与「无剪贴板不显示已复制」两条回归测试 |
| 边界 | 同上 | 仍为只读 + 显式复制；不改数据 |

快速连点两条事实时，旧请求晚到曾可能把原文挂到新事实下面；这一期用目标 id 守卫消除竞态，并让剪贴板不可用时如实失败。

### 第 98 期：矩阵防碰撞增加标题与标签维度

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 指纹维度 | `backend/services/visibility_contracts.py`、`collision_guard.py` | `NoteFingerprint` 增加 `hashtags`；候选与历史指纹都带标签 |
| 额外判定 | `backend/services/geo_matrix.py` | `XHS_GEO_MATRIX=1` 时，在 topic / visual / schedule 之外增加标题词面 Jaccard（≥0.8）与标签集合重叠（≥0.6）；命中作为阻断项 |
| 边界 | 同上 | 关闭时只走原三维度；不依赖训练数据 |
| 环境登记 | `.env.example`、deploy、门禁白名单 | 新增 `XHS_GEO_MATRIX` |

#106 的完整 GEO 矩阵会学习「哪些维度在哪个账号/垂类重要」；这个子集先补上当前可计算、无需训练的标题与标签两个维度。

### 第 99 期：评审页预览跨账号矩阵碰撞

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 待审读面 | `backend/api/routes/review.py` | `XHS_MATRIX_COLLISION=1` 时在 pending review 里附带 `matrix_collision` 报告；关闭时不新增字段 |
| 前端组件 | `frontend/src/components/ReviewMatrixCollision.vue` | 折叠展示每个碰撞账号、相似度、时间差、原因与建议动作；无 findings 时不渲染 |
| 类型与文案 | `frontend/src/types/review.ts`、locales | 中英文案同步，i18n 2532 keys |
| 边界 | 同上 | 只读预览；不写账本、不改文案；真正发布仍由 publish_gate 复核 |

#38/#106 的碰撞检测此前只在发布门触发；现在审核者能在通过前看到「和哪个账号的哪篇笔记重叠、为什么」，提前处理而不必等到发布被拒。

### 第 100 期：重试上下文隔离（ForkDecisionIsolator 子集）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 隔离策略 | `backend/services/fork_isolation.py` | `XHS_FORK_ISOLATION=1` 时，重建重试上下文只保留最新一条「【纠偏】」消息，移除更早的失败纠偏 |
| 出口 | `backend/agents/base.py` | `_llm_structured` 重试时使用隔离函数；关闭时纠偏消息仍按原逻辑累积 |
| 边界 | 同上 | 不改变重试次数、接受/拒绝规则或结构化链；不引入并行 provider 分叉 |
| 环境登记 | `.env.example`、deploy、门禁白名单 | 新增 `XHS_FORK_ISOLATION` |

ForkDecisionIsolator 的目标是让失败分支不条件化下一次决策；这一期先隔离「模型看到的历史纠偏」，跨 provider 并行分叉仍需真实多路由运行时。

### 第 101 期：评论线程上下文（AffToM 的确定性子集）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 线程上下文 | `backend/services/affective_threads.py` | 按 `reply_to` 找根评论、参与者和 affect 线索（question / gratitude / complaint / urgency / price），带环保护 |
| 工具读面 | `backend/tools/xhs/engagement.py` | `XHS_AFFTOM=1` 时 `fetch_pending_comments` 为每条评论附带 `thread_context`；关闭时返回原字段 |
| 边界 | 同上 | 只做确定性结构化与关键词线索；不生成回复、不推断隐藏信念 |
| 环境登记 | `.env.example`、deploy、门禁白名单 | 新增 `XHS_AFFTOM` |

AffToM 关注评论区多方的心智状态；这一期先给出「谁回复谁、同一串里有哪些人、带有怎样的情绪/意图线索」，为人工回复或后续生成提供上下文。

### 第 102 期：有界本地指令摘要（EPIC 的确定性子集）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 摘要策略 | `backend/services/instruction_memory.py` | 从当前叶事实生成有界「长期指令」：证据数/时间优先、单行压缩、字符上限 + 1MB UTF-8 硬上限，超出标注未展开条数 |
| 召回出口 | `backend/memory/hy/recall.py` | `XHS_EPIC_MEMORY=1` 时把摘要附在第一条 hy 召回结果后；可与 #100 的推理态同时开启 |
| 边界 | 同上 | 关闭时正文不变；不改变事实链、不做跨会话训练或独立本地库 |
| 环境登记 | `.env.example`、deploy、门禁白名单 | 新增 `XHS_EPIC_MEMORY` |

EPIC 强调「把长期有效的指令留在本地且保持有界」；这一期先把事实链压缩成有上限的指令摘要并送进召回，而不是无界拼接全部历史。

### 第 103 期：审核中断的任务/上下文双 ID

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 身份生成 | `backend/services/interrupt_identity.py` | 计算稳定 `{task_id, context_id}`：task 为线程 id，context 为线程 + phase + 可发布内容哈希 |
| 中断/读面 | `backend/agents/nodes/review_gate.py`、`backend/api/routes/review.py` | interrupt payload 与 `/api/review/pending` 都返回 `interrupt_context` |
| 提交校验 | 同上 | `expected_task_id` / `expected_context_id` 可选；不匹配返回 409 `interrupt_context_mismatch`；提交事件记录两者 |
| 前端 | `frontend/src/api/reviewGuard.ts` | 从 pending 回显 task/context id；旧 payload 缺字段时发送行为不变 |
| 边界 | 同上 | 仅审核中断；其他 gate 与外部异步回调未接入 |

#108 要求外部异步恢复时同时保留 task 与 interrupt-context 两个 ID；这一期先在审核流程把这对 ID 显式化、校验并写入事件。

### 第 104 期：裁剪后规则重锚（ARCBench 的确定性子集）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 规则抽取 | `backend/services/active_rules.py` | 从 L0 抽取显式规则行（禁止/不得/必须/务必/不要/严禁/…），限制条数与字符预算，生成 `<active_rules_reanchor>` 块 |
| 编译器出口 | `backend/context/compiler.py` | 仅当预算裁剪真的移除了 L4/L5 条目时追加；块放在最后一个保留层之后，未裁剪时不追加 |
| 边界 | 同上 | L0-L3 静态前缀仍不裁剪；关闭时编译结果逐字节一致；不引入 LLM 摘要管线 |
| 环境登记 | `.env.example`、deploy、门禁白名单 | 新增 `XHS_RULE_REANCHOR` |

ARCBench 的经验是规则固定在长前缀里会在上下文被压缩后失去约束力；这一期在真实发生裁剪（含 #63 的阶段预算）时，把 L0 中仍有效的规则行重新钉到末尾。

### 第 105 期：场景化视觉参考记忆（ScopeMem 的确定性子集）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 参考库 | `backend/services/visual_reference_memory.py` | 每账号每场景最多 20 条参考（主题/风格/版式/调色板/封面与 3 条图 prompt 摘要），按指纹去重、追加更新 |
| 召回 | 同上 | 优先同场景，再用中文二元组 / 英文词 token 重叠排序，最多取 2 条；无图像 embedding、无网络 |
| 设计器出口 | `backend/agents/visual_designer.py` | `XHS_SCOPE_MEMORY=1` 时把参考摘要放进 prompt，生成后追加新参考；关闭时不读不写、prompt/plan 形状不变 |
| 边界 | 同上 | 参考仅作风格连续性提示，不是硬约束；写入失败只记 debug，不阻断设计 |
| 环境登记 | `.env.example`、deploy、门禁白名单 | 新增 `XHS_SCOPE_MEMORY` |

ScopeMem 强调视觉记忆应按场景局部化；这一期先把「同场景历史参考」做成有界、可召回的库，图像 patch/embedding 仍是后续缺口。

### 第 106 期：剩余设计的占位契约（#113 / #70）

| 占位项 | 位置 | 行为 |
| --- | --- | --- |
| MCP skills 钉扎 | `backend/services/mcp_skills_pinning.py` | `parse_skill_pins` 解析 `name=sha256` 白名单，`verify_skill` 只允许摘要完全匹配的技能/剧本；未列出或被改写一律拒绝 |
| 多模态检索协议 | `backend/services/multimodal_search.py` | 定义 `MultimodalSearchProvider`、`MultimodalSearchReport` 与只接受 http(s) 图片 URL 的规范化入口；无 provider 时明确返回 `checked=false / provider_not_configured`，不伪装成成功空结果 |
| 边界 | 同上 | 两者均**未接入运行时**：仓库没有外部 MCP skills 客户端，也没有带图检索 provider；不读数据库、不发网络请求 |
| 后续接缝 | 台账审计 | 外部客户端/provider 就位后，只需让对应加载器调用这两个入口，并补集成测试 |

这一期按「先占位」的要求把两个缺失外部依赖的设计固化成语义明确、可单测的契约；不做假 provider，也不把未接线说成已接线。

### 第 107 期：容器非 root 预检占位（#117）

| 占位项 | 位置 | 行为 |
| --- | --- | --- |
| 预检契约 | `backend/services/container_preflight.py` | 检查当前 uid、Playwright 浏览器目录可读可执行、`HF_HOME` 可写、镜像 seed 目录可读、临时目录可写、`omp` 不在 `/root`、`Xvfb` 可用；返回 JSON 化报告 |
| 容器内脚本 | `scripts/container_nonroot_preflight.py` | 镜像构建/启动后在候选容器内运行，`--json` 输出检查结果，全部通过退出 0，否则 1 |
| 边界 | 同上 | **不改 Dockerfile 默认 USER**；不启动容器、不联网；仅把 #117 的四个未验证假设变成可执行的检查清单 |
| 现状 | 台账审计 | WSL 有 podman；第 108 期通过 `docker.m.daocloud.io` 免费镜像站已成功拉取 `python:3.11-slim` 基础镜像，但完整应用镜像与非 root 验证仍未做 |

### 第 108 期：本地 Chinese-CLIP 多模态向量与本地图像检索（#64/#70 本地子集）

| 接线项 | 位置 | 行为 |
| --- | --- | --- |
| 本地向量 | `backend/services/local_clip.py` | `XHS_LOCAL_CLIP=1` 时懒加载 Apache-2.0 的 `OFA-Sys/chinese-clip-vit-base-patch16`（优先 `$HF_HOME/models/chinese-clip-vit-base-patch16`，否则 HuggingFace 缓存/镜像）；CPU 推理放在工作线程，输出 512 维 L2 归一化向量；不调用任何云 API |
| 视觉参考语义召回 | `backend/services/visual_reference_memory.py` | 开启本地向量后，记录参考时额外保存文本 embedding；召回按 CLIP 余弦相似度排序并保留同场景优先；embedding 失败只记 debug 并退回 token 重叠召回 |
| 本地文本→图片检索 | `backend/services/local_image_search.py` | `LocalImageIndex.search(query, directories)` 只扫描显式给出的本地目录（jpg/png/webp，上限 200），按路径+mtime+大小缓存图像向量，返回带分数的本地命中；关闭时明确 `checked=false / local_clip_disabled` |
| 环境登记 | `.env.example`、deploy、门禁白名单 | 新增 `XHS_LOCAL_CLIP` |
| 边界 | 同上 | 不自动扫描用户目录、不上传图片、不联网检索；模型权重 753MB 保存在 gitignored 的 `.hf-cache`，不入库；尚未把 `LocalImageIndex` 接入 `trend_scout`，外部 `MultimodalSearchProvider` 入口仍是占位 |

本机实测（Windows venv，无任何 API key）：用本地权重加载 Chinese-CLIP，`embed_texts` 返回 `3×512` 向量且模长约 1；`LocalImageIndex.search("蓝天", ...)` 在含蓝/红两张本地图片的目录上返回 `checked=true`，蓝色图片排第一。模型加载约 9 秒，单次文本/图片检索约 0.6–0.7 秒。

## 测试与开发

```bash
# 后端
pytest
ruff check .
ruff format --check .
mypy backend

# 前端
cd frontend
npm run test:run
npm run type-check
npm run i18n:check
npm run build
```

Fixture 驱动的视觉与性能审计（针对 `vite preview` 的生产构建运行）：

```bash
node scripts/visual-qa.mjs --base http://127.0.0.1:4174 --pages showcase,home,dashboard,review --themes light,dark --viewport desktop --tag local
node scripts/perf-audit.mjs --base http://127.0.0.1:4174 --tag local --pages showcase,home,dashboard,history,analytics,review
```

hy-memory 集成附带 40 个单测（bridge + agent 接线，默认关闭——无需引擎即可跑），并有一套 63 项断言的端到端功能测试；依赖已升级到 hy-memory 2.0.16，接入方式与引擎已知行为见[集成说明](./docs/hy-memory.md)。

更多文档：

- [架构约定](./docs/architecture-conventions.md)
- [任务图规划](./docs/planning.md)
- [上下文编译器基线](./docs/context-compiler-baseline.md)
- [工具运行时](./docs/tool-runtime.md)
- [结果学习](./docs/outcome-learning.md)
- [发布动作协议](./docs/publish-action-protocol.md)
- [测试指南](./docs/testing-guide.md)
- [前端 UX 与交互规范](./docs/frontend-ux-optimization.md)
- [前端说明：Atelier 设计系统、动效与性能](./frontend/README.md)
- [部署指南](./docs/deployment.md)
- [执行平面：租约 / 接管 / 边界](./docs/execution-plane.md)
- [Agent OS 升级：差距审计与路线](./docs/agent-os-upgrade-2026q4.md)
- [AI 时代个人增长引擎：架构升级路线图](./docs/personal-growth-engine-roadmap.md)
- [hy-memory 集成](./docs/hy-memory.md)
- [配置参考](./docs/configuration.md)
- [API 参考](./docs/api-reference.md)
- [安全注意事项](./docs/security.md)
- [贡献指南](./CONTRIBUTING.md)

## 许可证

MIT License，详见 [LICENSE](./LICENSE)。
