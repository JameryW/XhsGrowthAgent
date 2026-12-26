# XHS Growth Agent Frontend

Vue 3 前端，采用「暖纸杂志 × 墨色工作室」设计主题（Atelier）：
暖象牙纸画布、墨色侧栏、朱砂红 / 松石绿 / 琥珀语义色与衬线展示标题。

## 技术栈

- **Vue 3.4** + Composition API
- **Vite 5.0** - 构建工具
- **Tailwind CSS 3.4** - 样式框架
- **Pinia 2.1** - 状态管理
- **Vue Router 4.3** - 路由

## 开发

```bash
# 安装依赖
npm install

# 启动开发服务器
npm run dev
# 访问 http://localhost:3000

# 构建生产版本
npm run build

# 预览生产构建
npm run preview
```

## 目录结构

```
frontend/
  src/
    api/          # API 客户端
      client.ts   # 基础客户端配置
      review.ts   # Review API
      workflow.ts # Workflow API
    components/   # 可复用组件
      ContentCard.vue
      NeonButton.vue
      WorkflowNode.vue
    router/       # 路由配置
    stores/       # Pinia 状态管理
      review.ts   # Review 状态
      workflow.ts # Workflow 状态
    styles/       # 全局样式
    types/        # TypeScript 类型定义
      review.ts   # Review 类型
      workflow.ts # Workflow 类型
    views/        # 页面组件
      Analytics.vue  # 数据分析页
      Dashboard.vue  # 仪表盘
      Home.vue       # 首页
      Review.vue     # 人工审核页
```

## 页面说明

| 页面 | 路径 | 功能 |
|-----|------|-----|
| 首页 | `/` | 项目介绍和入口 |
| 仪表盘 | `/dashboard` | 工作流进度展示 |
| 审核 | `/review` | 人工审核内容 |
| 分析 | `/analytics` | 数据分析报告 |

## API 类型同步

前端类型从后端 OpenAPI 规范自动生成:

```bash
# 从根目录运行
./scripts/generate_types.sh
```

生成的类型文件:
- `frontend/src/types/review.ts`
- `frontend/src/types/workflow.ts`

## 设计主题

统一设计令牌位于 `src/styles/atelier.css`，可复用的组件原语以 `.studio-*` 命名：

- **画布**: 暖象牙纸色 `#f3eee5`（暗色 `#10110f`），带轻点阵纹理
- **语义色**: 朱砂红 `#df463d`、松石绿 `#1e7d6c`、琥珀 `#b57f2c`
- **字体**: 大标题 / 关键数字使用 `--studio-font-display` 衬线展示字体，正文使用 Inter / 系统中文无衬线
- **容器**: `.studio-card`（纸感描边卡片）、`.studio-card-stage`（墨色舞台）、`.studio-chip`、`.studio-btn`、`.studio-field`
- **页面头部**: `PageHeader` 输出 `.studio-page-header`
- **动效**: 统一支持 `prefers-reduced-motion`；展示页入场、环境光漂浮、能力条滚动、卡片聚光与按钮扫光全部使用 `transform/opacity` 合成层动画，`v-motion-pause` 在元素离开视口时暂停循环，能力条移动端改为原生横向滑动

可选的视觉 QA 脚本 `scripts/visual-qa.mjs` 使用浏览器端 API fixtures 截取亮暗主题与移动视口预览，不写业务数据。

## 性能约定

- 路由预取遵循「用户意图优先」：`AgentTUI` 等重路由只在选择自由创作、悬停/聚焦导航项或明确操作时加载；空闲预取仅预热轻量 Start 页面。
- 避免大面积 `filter: blur()` / `backdrop-filter`，用径向渐变与不透明纸面替代；全局旧 `backdrop-blur-*` 工具类已被 Atelier 样式中和。
- 异步导航栏渲染前先占位，防止首屏 CLS；屏幕外卡片和图表使用 `content-visibility: auto`。
- Tailwind 的常用色阶（slate/rose/violet/teal/amber 等）与 `white/black` 已在 `tailwind.config.js` 中统一映射到 Atelier 暖色纸面体系，旧组件样式会自动归一到同一视觉语言。
- 保留 Tailwind utility 的旧组件无需逐类重写；新页面优先使用 `.studio-*` 原语与 `--studio-*` 变量。
- 可用 `node scripts/perf-audit.mjs --base http://127.0.0.1:4174 --tag local` 对生产预览进行交互与滚动性能采样（需先启动 `npm run dev` 或 `vite preview`）。

## 测试

```bash
# 单元测试
npm run test

# E2E 测试
npm run test:e2e
```
