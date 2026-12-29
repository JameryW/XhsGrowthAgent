#!/usr/bin/env node
/**
 * Visual QA harness for the authenticated workspace and public pages.
 *
 * It connects Playwright's CDP client to Blood Browser (see blood-browser.mjs)
 * against a running Vite server and serves deterministic API fixtures in the
 * browser so design changes can be reviewed without a live backend account.
 * Research-only tool: does not mutate application data.
 *
 * Usage:
 *   node scripts/visual-qa.mjs [--base http://127.0.0.1:3000] [--out DIR]
 *                              [--themes light,dark] [--pages showcase,home,...]
 *                              [--viewport desktop|mobile|all] [--tag baseline]
 */
import { mkdir, writeFile } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { launchBloodBrowser } from './blood-browser.mjs'

const __dirname = dirname(fileURLToPath(import.meta.url))
const args = process.argv.slice(2)
function arg(name, fallback) {
  const index = args.indexOf(`--${name}`)
  return index >= 0 && args[index + 1] ? args[index + 1] : fallback
}
const BASE = arg('base', 'http://127.0.0.1:3000')
const OUT = resolve(arg('out', resolve(__dirname, '../../.trellis/tasks/12-26-frontend-visual-refresh/research')))
const TAG = arg('tag', 'current')
const THEMES = arg('themes', 'light').split(',')
const VIEWPORTS = arg('viewport', 'desktop')
const PAGE_FILTER = arg('pages', 'all')
const SCROLL_Y = Number(arg('scroll', '0'))

const USER = { id: 'user-lumi', username: 'lumi.studio' }
const ACCOUNTS = [
  { id: 'acc_lumi', name: '暖屿生活 LUMI', is_active: true, niche: '家居', niche_source: 'manual', created_at: '2026-10-08T09:00:00Z', updated_at: '2026-12-22T08:00:00Z' },
  { id: 'acc_mori', name: '森系手记 MORI', is_active: false, niche: '美妆', niche_source: 'manual', created_at: '2026-11-02T09:00:00Z', updated_at: '2026-12-20T08:00:00Z' },
  { id: 'acc_weekend', name: '周末去哪里', is_active: false, niche: '旅行', niche_source: 'manual', created_at: '2026-11-19T09:00:00Z', updated_at: '2026-12-18T08:00:00Z' },
]

const THREAD = 'thread-lumi-winter-20261226'
const WORKFLOWS = [
  { thread_id: THREAD, account_id: 'acc_lumi', phase: 'reviewing', status: 'awaiting_review', dry_run: false, auto_publish: false, progress_percent: 72, workflow_mode: 'trend', label: '冬日治愈系客厅 · 趋势创作', showcase_visibility: 'private', created_at: '2026-12-26T02:10:00Z', updated_at: '2026-12-26T03:42:00Z', error: null },
  { thread_id: 'thread-lumi-coffee-20261223', account_id: 'acc_lumi', phase: 'completed', status: 'completed', dry_run: false, auto_publish: false, progress_percent: 100, workflow_mode: 'trend', label: '一人食咖啡角 · 爆款复盘', showcase_visibility: 'public', showcase_public_id: 'public-lumi-home-coffee', created_at: '2026-12-23T04:20:00Z', updated_at: '2026-12-24T09:15:00Z', error: null },
  { thread_id: 'thread-lumi-flagrance-20261221', account_id: 'acc_lumi', phase: 'creating', status: 'running', dry_run: true, auto_publish: false, progress_percent: 46, workflow_mode: 'brief', label: '冬日香氛礼盒 · 品牌 Brief', showcase_visibility: 'private', created_at: '2026-12-21T06:20:00Z', updated_at: '2026-12-21T06:49:00Z', error: null },
  { thread_id: 'thread-lumi-renovation-20261218', account_id: 'acc_lumi', phase: 'error', status: 'error', dry_run: false, auto_publish: false, progress_percent: 55, workflow_mode: 'brief', label: '旧房改造避坑指南', showcase_visibility: 'private', created_at: '2026-12-18T02:10:00Z', updated_at: '2026-12-18T02:46:00Z', error: '平台授权已过期，请重新登录小红书账号后继续。' },
]

const COPY_TITLE = '把冬天过成一首慢歌｜5 个低成本居家仪式感'
const WORKFLOW_STATE = {
  thread_id: THREAD,
  account_id: 'acc_lumi',
  label: '冬日治愈系客厅 · 趋势创作',
  phase: 'reviewing',
  status: 'awaiting_review',
  current_agent: 'review_gate',
  progress_percent: 72,
  workflow_mode: 'trend',
  next_steps: ['review_gate'],
  created_at: '2026-12-26T02:10:00Z',
  updated_at: '2026-12-26T03:42:00Z',
  agent_timeline: [
    { agent: 'trend_scout', started_at: '2026-12-26T02:10:02Z', completed_at: '2026-12-26T02:10:41Z', duration_seconds: 39, status: 'success' },
    { agent: 'content_strategist', started_at: '2026-12-26T02:10:41Z', completed_at: '2026-12-26T02:11:28Z', duration_seconds: 47, status: 'success' },
    { agent: 'copywriter', started_at: '2026-12-26T02:11:28Z', completed_at: '2026-12-26T02:12:55Z', duration_seconds: 87, status: 'success' },
    { agent: 'visual_designer', started_at: '2026-12-26T02:12:55Z', completed_at: '2026-12-26T02:13:51Z', duration_seconds: 56, status: 'success' },
  ],
  trend_data: {
    hot_topics: [
      { topic: '冬日宅家仪式感', heat_score: 92, heat_percentage: 92, growth_rate: 31, related_keywords: ['氛围感', '宅家', '治愈'] },
      { topic: '低成本软装改造', heat_score: 86, heat_percentage: 86, growth_rate: 18, related_keywords: ['软装', '出租屋改造'] },
      { topic: '暖冬居家好物', heat_score: 78, heat_percentage: 78, growth_rate: 12, related_keywords: ['取暖', '家居好物'] },
    ],
    trending_keywords: ['冬日宅家', '氛围感客厅', '低成本改造', '治愈系', '独居生活'],
    niche_opportunities: [
      { topic: '独居女生的冬日客厅', potential_score: 89, audience_match: '25-34 岁都市独居女性', entry_barrier: 'low' },
      { topic: '百元暖冬软装清单', potential_score: 84, audience_match: '租房改造人群', entry_barrier: 'medium' },
    ],
  },
  content_plan: {
    selected_topic: '低成本打造冬日治愈系客厅',
    content_angle: '用 5 个不费力的小改变，把出租屋的客厅变成愿意待上一整天的暖冬角落。',
    content_type: 'note',
    target_audience: '25-34 岁重视生活品质的都市女性',
    key_points: ['暖光源是氛围的第一步', '用织物和木色叠加温度', '留白比堆满更有呼吸感', '预算控制在 500 元以内'],
    suggested_timing: '周五 20:00-22:00',
    hashtags: ['#家居好物', '#冬日居家', '#氛围感客厅', '#出租屋改造', '#生活仪式感'],
    urgency: 'trending',
  },
  copy_content: {
    title_candidates: [COPY_TITLE, '出租屋也能很温暖｜冬日客厅改造清单', '花小钱办大事的 5 个居家小心思'],
    selected_title: COPY_TITLE,
    body_text: '下班回家，把大灯关掉的那一刻，我才觉得冬天真的开始了。\n\n最近没有买什么大件，只是把客厅重新整理了一遍：沙发旁加了一盏暖光落地灯，茶几换成藤编托盘，毯子从柜子里拿出来搭在沙发扶手上。很神奇，同样的房间，好像突然有了温度。\n\n分享这 5 个花费不高、但幸福感很具体的小改变：\n\n01 把冷白光换成 2700K 的暖光，角落立刻松弛下来。\n02 沙发区用“毯子 + 抱枕 + 地毯”做三层柔软叠加。\n03 给杂物一个好看的家，藤编和玻璃是永远不会出错的材质。\n04 留一面墙不要挂满，给视线一点呼吸感。\n05 点上木质调香薰，让气味成为回家的信号。\n\n家不需要很大，也不需要很贵。愿你这个冬天，也有一个让自己想早点回去的角落。',
    hashtags: ['#家居好物', '#冬日居家', '#氛围感客厅', '#出租屋改造', '#生活仪式感'],
    cta: '你冬天最喜欢宅在家里的哪个角落？评论区和我聊聊吧。',
    emoji_usage: ['🍂', '☕', '🕯️'],
    tone: 'friendly',
  },
  visual_plan: {
    cover_prompt: '暖调胶片感的冬日客厅一角，2700K 暖光、奶油色针织毯、原木茶几与一杯热咖啡，画面留白，日系杂志构图',
    image_count: 4,
    image_prompts: ['封面：暖光客厅全景，低机位', '细节：针织毯与陶杯', '对比：开灯前后氛围'],
    layout_style: '暖调杂志拼贴',
    color_palette: ['#C96F4A', '#F3E6D3', '#5F6F52'],
    font_suggestion: '宋体标题 + 细黑体正文',
    brand_elements: ['手写感标注', '细边框留白'],
  },
  content_versions: [
    { version_id: 'v1', title: COPY_TITLE, tone: 'friendly', word_count: 386, score: 88 },
  ],
  optimization_analysis: {
    gaps: ['开头的场景感可以更强', '缺少具体的预算数字'],
    suggestions: ['补充 500 元预算分配', '封面使用前三秒对比图'],
    viral_patterns: ['数字清单式标题', '第一人称场景开头'],
  },
}

const PUBLIC_CASES = [
  {
    public_id: 'public-lumi-home-coffee', title: '一个人的咖啡角，也可以是家里最治愈的 1㎡', summary: '从趋势洞察到成稿发布，完整呈现 AI 如何把“独居生活”的模糊灵感，推演为一篇可执行、可复盘的居家内容。', status: 'completed', phase: 'completed', workflow_mode: 'brief', created_at: '2026-12-20T06:00:00Z', updated_at: '2026-12-24T09:15:00Z', featured: true, featured_rank: 1, replay_available: true, key_step_count: 8, has_final_summary: true, has_publish_result: true,
    result_preview: { topic: '出租屋咖啡角改造', summary: '不拆不改，用一盏灯、一块木板和一只喜欢的杯子，在客厅边缘搭出属于自己的晨间咖啡角。', title: '1㎡ 咖啡角｜租房党的低成本晨间仪式', hashtags: ['#出租屋改造', '#咖啡角', '#独居生活', '#家居好物'], key_points: ['先确定动线与插座位置', '用同色系收纳减少视觉噪音', '灯光优先于昂贵器具'] },
    result: { title: '1㎡ 咖啡角｜租房党的低成本晨间仪式', topic: '出租屋咖啡角改造', summary: '不拆不改，用一盏灯、一块木板和一只喜欢的杯子，在客厅边缘搭出属于自己的晨间咖啡角。', hashtags: ['#出租屋改造', '#咖啡角', '#独居生活', '#家居好物'], key_points: ['先确定动线与插座位置', '用同色系收纳减少视觉噪音', '灯光优先于昂贵器具'], target_audience: '22-32 岁租房独居青年', visual: { layout: '暖调杂志拼贴', image_count: 5, palette: ['#B86B4B', '#F3E6D3', '#566650'] }, publish: { status: 'published', published_at: '2026-12-24T10:00:00Z' }, metrics: { views: 128400, likes: 6840, collects: 5320, comments: 386, shares: 419, engagement_rate: 0.083 }, prediction: { estimated_reach: 96000, estimated_engagement: 7600, viral_probability: 0.78, confidence: 0.86, pmf_score: 82, verdict: '值得投入' } },
  },
  {
    public_id: 'public-winter-living', title: '把 500 元花在刀刃上：出租屋暖冬改造', summary: '围绕“冬日宅家”热点，拆解受众情绪、内容角度与发布节奏，最终产出 3 版标题与 5 个可拍画面。', status: 'completed', phase: 'completed', workflow_mode: 'trend', created_at: '2026-12-15T07:20:00Z', updated_at: '2026-12-18T11:00:00Z', featured: false, replay_available: true, key_step_count: 7,
    result_preview: { topic: '500 元暖冬软装清单', summary: '从 36 个上升话题里选出“低成本氛围感”，用预算清单切入，兼顾收藏价值与讨论度。', hashtags: ['#低成本改造', '#冬日居家', '#租房生活'], key_points: ['预算有限时先改光', '织物决定空间温度'] },
  },
  {
    public_id: 'public-morning-light', title: '早晨 7 点的光，如何拍出松弛感', summary: '同一扇窗，在三个时间段的光线分析与封面构图实验。', status: 'in_progress', phase: 'reviewing', workflow_mode: 'trend', created_at: '2026-12-22T01:20:00Z', updated_at: '2026-12-25T08:00:00Z', featured: false, replay_available: true, key_step_count: 5,
    result_preview: { topic: '自然光摄影技巧', summary: '正在人工审核阶段，保留了趋势判断与完整的视觉方案。', hashtags: ['#自然光摄影', '#居家拍照'] },
  },
  {
    public_id: 'public-fragrance-gift', title: '一份冬日香氛礼盒，如何讲出“被记得”的故事', summary: '从品牌 Brief 解析到场景化种草，展示商业内容如何在卖点与真实体验之间取得平衡。', status: 'completed', phase: 'completed', workflow_mode: 'brief', created_at: '2026-12-10T08:00:00Z', updated_at: '2026-12-13T09:45:00Z', featured: false, replay_available: true, key_step_count: 8,
    result_preview: { topic: '冬日香氛礼盒', summary: '把香调翻译成三个具体的记忆场景：雨后的木质书桌、刚晒过的毛毯、冬夜的热红酒。', hashtags: ['#香氛推荐', '#冬日礼物', '#生活仪式感'] },
  },
]

const ANALYTICS_POSTS = [
  { id: 'n1', title: COPY_TITLE, published_at: '2026-12-24T10:00:00Z', views: 128400, likes: 6840, collects: 5320, comments: 386, shares: 419, engagement_rate: 0.083, source: 'creator_center' },
  { id: 'n2', title: '1㎡ 咖啡角｜租房党的晨间仪式', published_at: '2026-12-19T10:00:00Z', views: 92400, likes: 4480, collects: 3910, comments: 247, shares: 288, engagement_rate: 0.079, source: 'creator_center' },
  { id: 'n3', title: '不扔东西的家，也可以很干净', published_at: '2026-12-14T10:00:00Z', views: 73100, likes: 3210, collects: 2470, comments: 165, shares: 141, engagement_rate: 0.071, source: 'creator_center' },
]
const FREE_DRAFTS = [
  {
    draft_id: 'draft-winter-evening', title: '冬夜客厅的一盏灯，治愈了我整个星期', hashtags: ['#冬日居家', '#氛围感', '#独居生活'],
    created_at: '2026-12-25T12:20:00Z', updated_at: '2026-12-25T13:05:00Z', published: true, post_id: 'post-winter-evening',
    post_url: 'https://www.xiaohongshu.com/explore/visual-qa-draft',
    last_evaluation: { overall_score: 88.5, decision: 'approved', summary: '场景感强，结构清晰。开头可以更快进入画面。', revision_hints: ['把预算清单前置到第二段'] },
    last_publish: { status: 'published', at: '2026-12-25T13:10:00Z' },
    last_analytics: { post_id: 'post-winter-evening', views: 46800, likes: 2180, collects: 1740, comments: 126, shares: 154, engagement_rate: 8.9, fetched_at: '2026-12-26T02:00:00Z' },
    engagement_trend: { views: 12800, delta_views: 3400, captured_at: '2026-12-26T02:00:00Z' }, style_id: 'style-warm-editorial', material_ids: ['material-lamp'],
    body: '关掉大灯，只留沙发旁的一盏落地灯。房间里突然安静下来，连窗外的风都变得温柔了。\n\n最近重新布置了客厅的一角，没有买新家具，只是把灯光换成了 2700K 暖光，把夏天收起来的毯子重新搭回沙发扶手上。晚上坐在这里看书或者发呆，都觉得这一天有了一个柔软的句号。\n\n分享几个不花什么钱、但能明显提升冬夜幸福感的小细节……',
    image_paths: ['/visual-qa/lamp.png'], niche: '家居', content_angle: '用一盏灯和一条毯子，给出租屋一个温柔的冬夜。', target_audience: '22-35 岁城市独居女性',
  },
  {
    draft_id: 'draft-coffee-corner', title: '一个人的晨间咖啡角：1㎡ 也可以很松弛', hashtags: ['#咖啡角', '#出租屋改造', '#独居生活'],
    created_at: '2026-12-23T23:40:00Z', updated_at: '2026-12-24T01:20:00Z', published: false,
    last_evaluation: { overall_score: 91, decision: 'approved', summary: '信息密度合适，视觉建议具体。', revision_hints: [] },
    last_publish: null, last_analytics: null, engagement_trend: null, style_id: 'style-warm-editorial', play_id: 'play-budget-list', material_ids: ['material-wood'],
    body: '早上最幸福的事，不是多睡十分钟，而是端着刚做好的拿铁，在自己的小咖啡角前坐一会儿。',
    image_paths: [], niche: '家居', content_angle: '把小户型里被浪费的角落改成日常仪式感发生地。', target_audience: '租房独居青年',
  },
  {
    draft_id: 'draft-scent-gift', title: '把“被记得”装进一份冬日香氛礼盒', hashtags: ['#香氛推荐', '#冬日礼物'],
    created_at: '2026-12-21T08:15:00Z', updated_at: '2026-12-21T08:48:00Z', published: false,
    last_evaluation: { overall_score: 74, decision: 'needs_revision', summary: '卖点较完整，但产品露出与情绪表达还可以更自然。', revision_hints: ['增加真实使用细节', '减少形容词堆叠'] },
    last_publish: { status: 'publish_failed', error_type: 'auth_expired', at: '2026-12-21T09:00:00Z' }, last_analytics: null, engagement_trend: null,
    body: '如果要选一份冬天送出去的礼物，我会选气味。它不占地方，却会在很久以后，让人突然想起某个被认真对待的瞬间。',
    image_paths: [], niche: '美妆', content_angle: '将香调转译为三段真实的生活记忆。', target_audience: '25-35 岁重视仪式感的都市女性',
  },
]
const SYSTEM_CONFIG_FIXTURE = {
  groups: [
    { id: 'llm_providers', keys: ['ANTHROPIC_API_KEY', 'OPENAI_API_KEY', 'DEEPSEEK_API_KEY', 'DASHSCOPE_API_KEY', 'XIAOMIMIMO_API_KEY'] },
    { id: 'ripple_cas', keys: ['RIPPLE_BASE_URL', 'RIPPLE_API_TOKEN', 'RIPPLE_ENABLED', 'RIPPLE_LLM_MODEL_PLATFORM', 'RIPPLE_LLM_MODEL_NAME', 'RIPPLE_LLM_API_KEY', 'RIPPLE_LLM_URL', 'RIPPLE_MAX_WAVES', 'RIPPLE_ENSEMBLE_RUNS', 'RIPPLE_SIMULATION_HORIZON', 'RIPPLE_LATE_RECHECK_TIMEOUT'] },
    { id: 'search_embedding', keys: ['TAVILY_API_KEY', 'XHS_EMBED_MODEL', 'XHS_EMBED_BASE_URL'] },
  ],
  items: [
    { key_name: 'ANTHROPIC_API_KEY', masked_value: '', is_set: false, is_param: false, updated_at: '' },
    { key_name: 'OPENAI_API_KEY', masked_value: '', is_set: false, is_param: false, updated_at: '' },
    { key_name: 'DEEPSEEK_API_KEY', masked_value: 'sk-••••••••3f9a', is_set: true, is_param: false, updated_at: '2026-12-20T10:00:00Z' },
    { key_name: 'DASHSCOPE_API_KEY', masked_value: '', is_set: false, is_param: false, updated_at: '' },
    { key_name: 'XIAOMIMIMO_API_KEY', masked_value: '', is_set: false, is_param: false, updated_at: '' },
    { key_name: 'RIPPLE_BASE_URL', masked_value: 'http://ripple-service:8080', is_set: true, is_param: false, updated_at: '2026-12-22T08:00:00Z' },
    { key_name: 'RIPPLE_API_TOKEN', masked_value: 'tok-••••••••c21d', is_set: true, is_param: false, updated_at: '2026-12-22T08:00:00Z' },
    { key_name: 'RIPPLE_ENABLED', masked_value: 'true', is_set: true, is_param: true, updated_at: '2026-12-22T08:00:00Z' },
    { key_name: 'RIPPLE_LLM_MODEL_PLATFORM', masked_value: 'magpie', is_set: true, is_param: false, updated_at: '2026-12-22T08:00:00Z' },
    { key_name: 'RIPPLE_LLM_MODEL_NAME', masked_value: 'magpie-deepseek-v4.1-flash', is_set: true, is_param: false, updated_at: '2026-12-22T08:00:00Z' },
    { key_name: 'RIPPLE_LLM_API_KEY', masked_value: 'mg-••••••••41ae', is_set: true, is_param: false, updated_at: '2026-12-22T08:00:00Z' },
    { key_name: 'RIPPLE_LLM_URL', masked_value: 'http://magpie:3425/v1', is_set: true, is_param: false, updated_at: '2026-12-22T08:00:00Z' },
    { key_name: 'RIPPLE_MAX_WAVES', masked_value: '4', is_set: true, is_param: true, updated_at: '2026-12-22T08:00:00Z' },
    { key_name: 'RIPPLE_ENSEMBLE_RUNS', masked_value: '', is_set: false, is_param: true, updated_at: '' },
    { key_name: 'RIPPLE_SIMULATION_HORIZON', masked_value: '24h', is_set: true, is_param: true, updated_at: '2026-12-22T08:00:00Z' },
    { key_name: 'RIPPLE_LATE_RECHECK_TIMEOUT', masked_value: '', is_set: false, is_param: true, updated_at: '' },
    { key_name: 'TAVILY_API_KEY', masked_value: 'tvly-••••••••8be2', is_set: true, is_param: false, updated_at: '2026-12-20T10:05:00Z' },
    { key_name: 'XHS_EMBED_MODEL', masked_value: 'local:BAAI/bge-small-zh-v1.5', is_set: true, is_param: false, updated_at: '2026-12-20T10:05:00Z' },
    { key_name: 'XHS_EMBED_BASE_URL', masked_value: '', is_set: false, is_param: false, updated_at: '' },
  ],
}

const PUBLIC_TELEMETRY_FIXTURE = {
  days: 7,
  events: [
    { event_name: 'replay_first_result_visible', viewport: 'mobile', source: null, status: null, mode: 'key', phase: null, error_type: null, view_mode: 'key', event_count: 86, measured_count: 84, p50_duration_ms: 112, p75_duration_ms: 218, cached: false },
    { event_name: 'replay_first_result_visible', viewport: 'mobile', source: null, status: null, mode: 'key', phase: null, error_type: null, view_mode: 'key', event_count: 41, measured_count: 41, p50_duration_ms: 48, p75_duration_ms: 76, cached: true },
    { event_name: 'replay_select_to_render', viewport: 'mobile', source: null, status: null, mode: 'key', phase: null, error_type: null, view_mode: 'key', event_count: 54, measured_count: 52, p50_duration_ms: 18, p75_duration_ms: 39, cached: true },
    { event_name: 'replay_select_to_render', viewport: 'desktop', source: null, status: null, mode: 'key', phase: null, error_type: null, view_mode: 'key', event_count: 33, measured_count: 33, p50_duration_ms: 14, p75_duration_ms: 27, cached: false },
    { event_name: 'showcase_view', viewport: 'mobile', source: 'showcase', status: null, mode: null, phase: null, error_type: null, view_mode: null, event_count: 174, measured_count: 0, p50_duration_ms: null, p75_duration_ms: null, cached: null },
    { event_name: 'replay_first_result_visible', viewport: 'desktop', source: null, status: null, mode: 'key', phase: null, error_type: null, view_mode: 'key', event_count: 12, measured_count: 12, p50_duration_ms: 184, p75_duration_ms: 396, cached: false },
  ],
}

const SAFETY_GATES_FIXTURE = {
  gates: [
    { key: 'jev_gate', env: 'XHS_JEV_GATE', category: 'publish', description: 'JevAct 发布决策门', enabled: true },
    { key: 'claim_audit', env: 'XHS_CLAIM_AUDIT', category: 'publish', description: '共识声明挑战', enabled: true },
    { key: 'reply_guard', env: 'XHS_REPLY_GUARD', category: 'dm', description: '私信回复护栏', enabled: true },
    { key: 'engagement_gate', env: 'XHS_ENGAGEMENT_GATE', category: 'dm', description: '互动频率护栏', enabled: false },
  ],
  total: 4,
  enabled: 3,
  recent_refusals: { window_hours: 24, total: 5, counts: { jev_gate_blocked: 2, claim_challenge_unresolved: 1, interlock_incomplete: 1, completion_incomplete: 1 } },
  generated_at: '2026-12-26T10:46:33+00:00',
}

const MATURITY_FIXTURE = {
  landed: [
    { layer: 'layer1', scheme: '#41', module: 'backend.services.state_compaction' },
    { layer: 'layer2', scheme: '#43', module: 'backend.services.jev_gate' },
    { layer: 'layer5', scheme: '#55', module: 'backend.memory.chain' },
  ],
  landed_count: 3,
  planned_count: 6,
  scheme_gaps: ['layer1:#19', 'layer2:#10', 'layer3:#46', 'layer4:#52'],
  scorecard: {
    layers: [
      { layer: 'layer1', landed: ['#41'], total: 2, ratio: 0.5, gates: [] },
      { layer: 'layer2', landed: ['#43'], total: 2, ratio: 0.5, gates: [] },
      { layer: 'layer5', landed: ['#55'], total: 2, ratio: 0.5, gates: [] },
    ],
    overall_ratio: 0.5,
    gaps: ['layer1:#19', 'layer2:#10', 'layer3:#46'],
    gates_passed: false,
    next_actions: ['补齐指标实测'],
  },
  gates_measured: true,
  gates_total: 4,
  measured_gates: [
    { layer: 'layer1', metric: 'compaction_ratio', value: 0.38, passed: true },
    { layer: 'layer2', metric: 'db_size_reduction', value: 0.12, passed: false },
  ],
  note: '只统计已有生产接缝的 scheme；运行期质量指标尚未全部接入。',
  missing_modules: [],
  generated_at: '2026-12-26T10:21:46+00:00',
}

const ACCEPTANCE_FIXTURE = {
  ok: true,
  version: 1,
  source_doc: 'docs/acceptance/signoff-request-2026-09-22.md',
  chase_checklist: 'docs/acceptance/signoff-chase-checklist.md',
  disclaimer: 'waived_risk_accepted means residual risk was accepted — it is NOT a pass. CI green must never count as signoff.',
  updated_at: '2026-12-20',
  replaces_human_signoff: false,
  waiver: { recorded_at: '2026-09-22', summary: 'Risk accepted; waived_risk_accepted ≠ passed.', replaces_signoff: false, next_global_review_at: '2027-01-14' },
  gates: [
    { id: 'G1', title: '三档走查', task: 't', owner_role: 'release owner', status: 'passed', conclusion: '三档流程实测通过', signed_by: 'release owner', signed_at: '2026-12-18', next_review_at: '2027-03-01', chase_action: '', is_passed: true, is_waived: false },
    { id: 'G2', title: '严格空态', task: 't', owner_role: '发布方', status: 'waived_risk_accepted', conclusion: '', signed_by: '', signed_at: '', next_review_at: '2027-01-14', chase_action: '空态复审', is_passed: false, is_waived: true },
    { id: 'G3', title: '发布权限复核', task: 't', owner_role: 'release owner', status: 'pending', conclusion: '', signed_by: '', signed_at: '', next_review_at: '', chase_action: '补齐人工签收', is_passed: false, is_waived: false },
  ],
}

const PENDING_REVIEW_FIXTURE = {
  thread_id: THREAD,
  phase: 'reviewing',
  status: 'awaiting_review',
  account_id: 'acc_lumi',
  review_etag: 'visual-qa-review-etag',
  copy_content: {
    title_candidates: ['冬夜客厅的一盏灯，治愈了我整个星期', '不买新家具，只换一盏灯：出租屋冬夜改造'],
    selected_title: '冬夜客厅的一盏灯，治愈了我整个星期',
    body_text: '关掉大灯，只留沙发旁的一盏落地灯。房间里突然安静下来，连窗外的风都变得温柔了。\n\n最近重新布置了客厅的一角，没有买新家具，只是把灯光换成了 2700K 暖光，把夏天收起来的毯子重新搭回沙发扶手上。晚上坐在这里看书或者发呆，都觉得这一天有了一个柔软的句号。\n\n分享几个不花什么钱、但能明显提升冬夜幸福感的小细节：一盏低色温落地灯、一条克重足够的盖毯、以及一个可以随手放热饮的小边几。',
    hashtags: ['#冬日居家', '#氛围感', '#独居生活'],
    cta: '你冬夜最喜欢待在家里哪个角落？评论区聊聊。',
    emoji_usage: ['🌙', '✨'],
    tone: 'friendly',
  },
  visual_plan: {
    cover_prompt: '暖调胶片质感：冬夜客厅一角，落地灯在米色墙面投下柔软光晕，沙发搭着粗针织毯子，边几上放一杯热茶。',
    image_count: 3,
    image_prompts: ['封面：暖光客厅全景', '细节：毯子纹理与灯罩', '收尾：热饮与翻开的书'],
    layout_style: '左图右文 · 暖调居家',
    color_palette: ['#8C4A32', '#E8D5B5', '#2F3A32', '#D97C62'],
    font_suggestion: '思源宋体标题 + 苹方正文',
    brand_elements: [],
  },
  content_plan: {
    selected_topic: '低成本打造冬日治愈系客厅',
    content_angle: '不买新家具，只用灯光与织物的触感，把出租屋客厅变成下班后的充电角落。',
    content_type: 'note',
    target_audience: '22-35 岁城市独居女性',
    key_points: ['2700K 暖光比大灯更能让人放松', '针织盖毯同时解决触感与视觉温度', '小边几让热饮和书有固定落点'],
    suggested_timing: '周四至周六 20:30-22:00',
    hashtags: ['#冬日居家', '#氛围感', '#独居生活'],
    urgency: 'medium',
    intent_branch: '低成本软装改造',
  },
  evaluation_result: {
    overall_score: 88.5,
    dimensions: [],
    decision: 'approved',
    revision_hints: ['把预算清单前置到第二段', '结尾可增加一个互动问题'],
    bias_warning: '',
    summary: '场景感强，结构清晰，开头可以更快进入画面。',
    status: 'ready',
  },
}

const ANALYTICS_DASHBOARD = {
  report: {
    account_id: 'acc_lumi', period: 'weekly', generated_at: '2026-12-26T04:00:00Z', data_as_of: '2026-12-26T04:00:00Z', snapshot_id: 'snap_visual_qa', engagement_rate_unit: 'fraction',
    report: '本周居家内容表现稳步走高。“冬日宅家”选题带来的收藏和评论显著高于账号均值，建议延续暖调、清单式的内容结构。',
    metrics: { total_posts: 12, total_engagement: 24200, avg_engagement_rate: 0.078, best_post_title: COPY_TITLE, trend_topics: ['冬日宅家仪式感', '低成本软装改造', '暖冬居家好物'] },
    insights: [
      { type: 'trend', message: '“冬日宅家仪式感”热度周环比上升 31%，仍处于内容供给的上升期。' },
      { type: 'opportunity', message: '预算清单类笔记的收藏率高出账号均值 22%，适合做系列化内容。' },
      { type: 'warning', message: '晚间 21 点后的发布互动偏低，建议把发布时间提前到 20 点。' },
    ],
    link_stats: { workflow_count: 12, linked_count: 9, link_rate: 0.75 },
  },
  performance: { account_id: 'acc_lumi', posts: ANALYTICS_POSTS, total: ANALYTICS_POSTS.length, engagement_rate_unit: 'fraction', data_as_of: '2026-12-26T04:00:00Z', snapshot_id: 'snap_visual_qa' },
  costs: { total_cost_usd: 46.8, period_cost_usd: 12.6, period: 'weekly', today_cost_usd: 2.1, budget_remaining_usd: 53.2, by_model: { 'deepseek-v4.1-flash': 12.6 }, circuit_open: false, updated_at: '2026-12-26T04:00:00Z' },
  period_summary: {
    period: 'weekly', data_as_of: '2026-12-26T04:00:00Z', snapshot_id: 'snap_visual_qa', engagement_rate_unit: 'fraction',
    current: { posts: 4, views: 386000, likes: 18400, comments: 1640, collects: 12800, shares: 980, engagement: 33820, avg_engagement_rate: 0.078 },
    previous: { posts: 3, views: 294000, likes: 13200, comments: 1190, collects: 9100, shares: 710, engagement: 24200, avg_engagement_rate: 0.071 },
  },
  account_id: 'acc_lumi', data_as_of: '2026-12-26T04:00:00Z', snapshot_id: 'snap_visual_qa', engagement_rate_unit: 'fraction',
}

const GROWTH_SCORECARD_FIXTURE = {
  person_id: 'person_lumi',
  period_days: 7,
  generated_at: '2026-12-26T04:00:00Z',
  composite_score: 81.4,
  observed_dimensions: 4,
  has_any_data: true,
  dimensions: {
    cognitive_compounding: {
      key: 'cognitive_compounding', weight: 0.3, value: 88, has_data: true, sample_count: 12,
      metrics: { captured: 18, distilled: 11, adopted: 5 }, empty_reason: null,
    },
    cross_channel_reach: {
      key: 'cross_channel_reach', weight: 0.25, value: 79.2, has_data: true, sample_count: 8,
      metrics: {
        metric_snapshots: 4, metrics_with_data: 3, synced_impressions: 128400,
        synced_engagements: 10652, engagement_rate: 0.0829,
      },
      empty_reason: null,
    },
    relationship_trust: {
      key: 'relationship_trust', weight: 0.25, value: 76.5, has_data: true, sample_count: 6,
      metrics: {}, empty_reason: null,
    },
    personal_leverage_roi: {
      key: 'personal_leverage_roi', weight: 0.2, value: 82, has_data: true, sample_count: 5,
      metrics: {}, empty_reason: null,
    },
  },
}

const GROWTH_REVIEW_FIXTURE = {
  review_id: 'rev_lumi_2026w52',
  snapshot_id: 'snap_lumi_2026w52',
  person_id: 'person_lumi',
  owner_user_id: USER.id,
  period_days: 7,
  created_at: '2026-12-26T04:00:00Z',
  scorecard: GROWTH_SCORECARD_FIXTURE,
  next_cycle_topics: ['冬日居家', '独居女生客厅', '出租屋低成本改造'],
  model_suggestions: [],
  markdown_brief: '# Growth Review (7d)\n\n综合分 81.4 · 4/4 维度有数据\n\n- 跨端触达 79.2 · 已同步 3 个渠道的真实指标\n- 认知复利 88.0 · 蒸馏中的知识卡正在成为可复用判断\n- 关系信任 76.5 · 值得安排下一轮读者回访\n- 个人杠杆 ROI 82.0 · 可复用工作流节省了重复劳动\n\n下一周期：延续暖居系列，测试精简 X 线程，并对比长文表现。',
}

const GROWTH_EVAL_GATE_FIXTURE = {
  version: 1,
  gates: {
    voice_fidelity: { score: 0.92, threshold: 0.85, passed: true, checks_passed: 12, checks_total: 13 },
    grounding_rate: { score: 0.96, threshold: 0.9, passed: true, checks_passed: 12, checks_total: 12 },
    native_fit: { score: 0.93, threshold: 0.85, passed: true, checks_passed: 12, checks_total: 13 },
    compliance_zero_leak: { score: 1, threshold: 1, passed: true, checks_passed: 12, checks_total: 12 },
  },
  all_passed: true,
  adaptive_harness_eligible: true,
}

const GROWTH_ADAPTIVE_FIXTURE = {
  version: 1,
  status: 'awaiting_opt_in',
  allowed: false,
  eligible: true,
  opted_in: false,
  reason: 'offline four-gate eval passed; explicit opt-in is still required for an A/B variant',
  gates_passed: { voice_fidelity: true, grounding_rate: true, native_fit: true, compliance_zero_leak: true },
  failed_gates: [],
  default_policy_unchanged: true,
  env_flag: 'XHS_ADAPTIVE_HARNESS',
}

const PERSONAL_IDENTITY_FIXTURE = {
  identity: {
    person_id: 'person_lumi', owner_user_id: USER.id, display_name: '暖屿生活 LUMI',
    bio: '把居家日常变成可复用的个人增长资产', primary_language: 'zh-CN',
    created_at: '2026-10-01T09:00:00Z', updated_at: '2026-12-26T04:00:00Z',
  },
  channels: [
    ['ch_xhs', 'xhs', '暖屿生活 LUMI', 'lumi-home', '暖屿生活 LUMI'],
    ['ch_x', 'x', '暖屿生活 LUMI · X', '@lumi_studio', 'LUMI on X'],
    ['ch_hongguo', 'hongguo', '暖屿短剧实验室', 'lumi-drama', '暖屿短剧实验室'],
    ['ch_douyin', 'douyin', '暖屿生活·抖音', 'lumi_douyin', '暖屿生活·抖音'],
    ['ch_bilibili', 'bilibili', '暖屿生活 B站', 'lumi_bili', '暖屿生活 B站'],
    ['ch_zhihu', 'zhihu', '暖屿生活·知乎', 'lumi-zhihu', '暖屿生活·知乎'],
    ['ch_weibo', 'weibo', '暖屿生活·微博', 'lumi-weibo', '暖屿生活·微博'],
    ['ch_wechat_mp', 'wechat_mp', '暖屿生活公众号', 'lumi-wechat', '暖屿生活公众号'],
  ].map(([channel_id, platform, display_name, account_ref]) => ({
    channel_id, person_id: 'person_lumi', owner_user_id: USER.id, platform,
    account_ref, display_name, scopes: ['channel:read', 'channel:write'],
    config: platform === 'x' ? { access_token_env: 'X_OAUTH2_ACCESS_TOKEN' } : { export_dir: `/srv/pgos/exports/${platform}` },
    is_active: true, created_at: '2026-12-01T09:00:00Z', updated_at: '2026-12-26T04:00:00Z',
  })),
}

const PERSONAL_CHANNELS_FIXTURE = PERSONAL_IDENTITY_FIXTURE.channels

const CHANNEL_METRIC_FIXTURES = [
  ['cmet_xhs', 'ch_xhs', 'xhs', true, 128400, 10652, 5980],
  ['cmet_x', 'ch_x', 'x', true, 38200, 2140, 860],
  ['cmet_douyin', 'ch_douyin', 'douyin', false, null, null, null],
].map(([snapshot_id, channel_id, platform, has_data, impressions, engagements, saves_or_shares]) => ({
  snapshot_id, owner_user_id: USER.id, person_id: 'person_lumi', channel_id, platform, has_data,
  impressions, engagements, saves_or_shares, conversions: null, cursor: null, raw: {},
  captured_at: '2026-12-26T04:00:00Z',
}))

const SCHEDULER_QUOTAS_FIXTURE = {
  policy: {
    person_id: 'person_lumi', owner_user_id: USER.id, channel_cooldown_seconds: 3600,
    daily_publish_limit: 5, daily_outreach_limit: 20, max_concurrent_jobs: 3,
    daily_llm_budget_usd: 5.0, updated_at: '2026-12-26T04:00:00Z',
  },
  usage: {
    publishes_today: 2, outreach_today: 4, llm_spend_today_usd: 1.8, active_leases: 0,
    last_channel_publish_at: {},
  },
}

const SCHEDULER_JOBS_FIXTURE = [
  {
    job_id: 'job_x_thread_001', person_id: 'person_lumi', owner_user_id: USER.id,
    channel_id: 'ch_x', kind: 'publish', idempotency_key: 'x:ast_lumi_01:20261227',
    run_at: '2026-12-27T12:00:00Z', estimated_cost_usd: 0.0, outreach_units: 0,
    status: 'queued', last_error: '', created_at: '2026-12-26T04:00:00Z',
  },
  {
    job_id: 'job_review_001', person_id: 'person_lumi', owner_user_id: USER.id,
    channel_id: '', kind: 'periodic_review', idempotency_key: 'review:2026-W52',
    run_at: '2026-12-28T00:00:00Z', estimated_cost_usd: 0.0, outreach_units: 0,
    status: 'completed', last_error: '', created_at: '2026-12-26T04:00:00Z',
  },
]

const MCP_TOOLS_FIXTURE = [
  { name: 'get_personal_model', description: 'Read the append-only PersonalModel.', access: 'read_only', input_schema: {}, mutates_external_state: false },
  { name: 'list_captures', description: 'List distilled knowledge cards in the Capture Inbox.', access: 'read_only', input_schema: {}, mutates_external_state: false },
  { name: 'get_growth_scorecard', description: 'Read the 4D Personal Growth Scorecard.', access: 'read_only', input_schema: {}, mutates_external_state: false },
  { name: 'submit_capture', description: 'Submit an untrusted capture for human review.', access: 'intent_only', input_schema: {}, mutates_external_state: false },
]

const MCP_AUDIT_FIXTURE = {
  server: {
    tool_count: 9,
    allowed_tools: ['get_personal_model', 'list_captures', 'get_growth_scorecard', 'submit_capture'],
    direct_write_tools: [],
    passed: true,
  },
  client: {
    server_count: 1,
    servers: [{ server_id: 'lumi-notes', display_name: 'LUMI Notes', allowed_tools: ['search'], timeout_seconds: 10, max_response_bytes: 65536 }],
    forced_trust_class: 'external_document',
    forced_verified: false,
    forced_layer: 'l5_observation',
  },
}

function ok(data) {
  return { success: true, data, error: null, timestamp: new Date().toISOString(), request_id: 'visual-qa' }
}

const unknownPaths = new Set()
function apiFixture(path, method = 'GET') {
  const p = path.replace(/^\/api/, '')
  if (p === '/auth/validate') return { valid: true, user: USER, expires_at: '2027-01-01T00:00:00Z' }
  if (p === '/auth/me') return { user: USER }
  if (p === '/accounts') return ACCOUNTS
  if (p === '/accounts/active') return ACCOUNTS[0]
  if (/^\/accounts\/[^/]+\/login\/status$/.test(p)) return { account_id: 'acc_lumi', status: 'logged_in', is_logged_in: true }
  if (p === '/workflow/list') return { workflows: WORKFLOWS, total: WORKFLOWS.length, limit: 50, offset: 0 }
  if (p === '/workflow/account-totals') return { totals: { acc_lumi: 4, acc_mori: 2, acc_weekend: 1 }, status: null }
  if (p.startsWith('/workflow/status/')) return WORKFLOW_STATE
  if (p.startsWith('/workflow/workspace/')) return { thread_id: THREAD, snapshot: null, artifacts: [], updated_at: WORKFLOW_STATE.updated_at }
  if (p.startsWith('/workflow/history/')) return { thread_id: THREAD, checkpoints: [], has_more: false }
  if (p.startsWith('/free/drafts/')) return { account_id: 'acc_lumi', drafts: FREE_DRAFTS, count: FREE_DRAFTS.length, truncated: false, status: 'all' }
  if (p.startsWith('/free/draft/')) {
    const id = decodeURIComponent(p.split('/').pop())
    const draft = FREE_DRAFTS.find(item => item.draft_id === id) || FREE_DRAFTS[0]
    return { draft_id: draft.draft_id, draft: { ...draft, account_id: 'acc_lumi' } }
  }
  if (p.startsWith('/analytics/dashboard/')) return ANALYTICS_DASHBOARD
  if (p.startsWith('/analytics/creator-stats/') && p.endsWith('/notes')) return { account_id: 'acc_lumi', items: [], total: 0, limit: 50, next_cursor: null, data_as_of: '2026-12-26T04:00:00Z', snapshot_id: 'snap_visual_qa', engagement_rate_unit: 'fraction' }
  if (p.startsWith('/analytics/creator-stats/') && p.endsWith('/suggestions')) return { suggestions: [] }
  if (p.startsWith('/analytics/creator-stats/') && p.endsWith('/quality')) return { quality: null }
  if (p.startsWith('/analytics/creator-stats/')) return { account_id: 'acc_lumi', fans: 48200, total: 12, notes: [], data_as_of: '2026-12-26T04:00:00Z', fetched_at: '2026-12-26T04:00:00Z', snapshot_id: 'snap_visual_qa', engagement_rate_unit: 'fraction' }
  if (p === '/analytics/performance/acc_lumi') return { posts: ANALYTICS_DASHBOARD.posts, total: 3, period: 'weekly' }
  if (p === '/analytics/costs') return { total_cost: 46.8, currency: 'CNY', breakdown: [] }
  if (p.startsWith('/analytics/learning-recommendations/')) return { recommendations: [], generated_at: null }
  if (p === '/evaluation/list') return { items: [], total: 0, limit: 20, offset: 0 }
  if (p === '/evaluation/trend') return { points: [], period: 'monthly' }
  if (p === '/growth/scorecard') return GROWTH_SCORECARD_FIXTURE
  if (p === '/growth/reviews') return [GROWTH_REVIEW_FIXTURE]
  if (p === '/growth/eval-gate') return GROWTH_EVAL_GATE_FIXTURE
  if (p === '/growth/adaptive-harness') return GROWTH_ADAPTIVE_FIXTURE
  if (p === '/personal/identity') return PERSONAL_IDENTITY_FIXTURE
  if (p === '/personal/channels') return PERSONAL_CHANNELS_FIXTURE
  if (p === '/scheduler/jobs') return SCHEDULER_JOBS_FIXTURE
  if (p === '/scheduler/quotas') return SCHEDULER_QUOTAS_FIXTURE
  if (p === '/channels/metrics/snapshots') return CHANNEL_METRIC_FIXTURES
  if (p === '/mcp/tools') return MCP_TOOLS_FIXTURE
  if (p === '/mcp/audit') return MCP_AUDIT_FIXTURE
  if (p.startsWith('/public/showcase/cases/')) {
    const id = decodeURIComponent(p.split('/').pop())
    return PUBLIC_CASES.find(c => c.public_id === id) || PUBLIC_CASES[0]
  }
  if (p === '/public/showcase/cases') return { cases: PUBLIC_CASES, total: PUBLIC_CASES.length, limit: 20, offset: 0, featured_public_id: PUBLIC_CASES[0].public_id }
  if (p.startsWith('/public/replays/') && p.endsWith('/final-summary')) {
    return { public_id: p.split('/')[3], status: 'completed', result: PUBLIC_CASES[0].result, stable: true }
  }
  if (p.startsWith('/public/replays/') && p.endsWith('/manifest')) {
    return { public_id: p.split('/')[3], view: 'key', steps: [], offset: 0, limit: 20, total_steps: 0, key_step_count: 0, technical_step_count: 0, has_more: false, technical_steps_available: false, workflow: PUBLIC_CASES[0] }
  }
  if (p.startsWith('/public/replays/')) return { public_id: p.split('/')[3], view: 'key', steps: [], offset: 0, limit: 20, total_steps: 0, key_step_count: 0, technical_step_count: 0, has_more: false, technical_steps_available: false, workflow: PUBLIC_CASES[0] }
  if (p === '/system/health') {
    return {
      status: 'ok',
      version: '0.1.0-visual-qa',
      timestamp: '2026-12-26T04:00:00Z',
      active_account: { id: 'acc_lumi', name: '暖屿生活 LUMI' },
      checks: {
        llm_providers: { status: 'ok', message: 'Gateway ready', providers: { magpie: { status: 'ok', configured: true, preview: null } } },
        ripple_cas: { status: 'disabled', configured: false, message: 'Optional module', reason: 'disabled' },
        database: { status: 'ok', mode: 'postgres', message: 'Connected' },
        memory_store: { status: 'ok', backend: 'postgres', semantic_index: true, message: 'Ready' },
      },
    }
  }
  if (p === '/system/niche-compliance') return { is_high_risk: false }
  if (p.startsWith('/system/risk-gates')) return { risk_gates: { active: [], active_count: 0 }, active: [], cdp_sessions: [], policy: null }
  if (p === '/public/telemetry') return { accepted: true }
  if (p === '/system-config') return SYSTEM_CONFIG_FIXTURE
  if (p === '/public/admin/telemetry/summary') return PUBLIC_TELEMETRY_FIXTURE
  if (p === '/system/safety-gates') return SAFETY_GATES_FIXTURE
  if (p === '/system/maturity') return MATURITY_FIXTURE
  if (p === '/system/acceptance-signoff') return ACCEPTANCE_FIXTURE
  if (p === '/console-users') return [{ id: USER.id, username: USER.username, created_at: '2026-10-01T09:00:00Z', is_current: true }]
  if (p === '/review/pending/anything' || p.startsWith('/review/pending/')) return PENDING_REVIEW_FIXTURE
  if (p.startsWith('/memory/facts/')) {
    return {
      account_id: 'acc_lumi',
      facts: [
        { fact_id: 'fact-warm-home', text: '偏好暖调居家场景与低饱和胶片质感', kind: 'preference', source: 'visual_qa', evidence_count: 3 },
        { fact_id: 'fact-gentle-title', text: '标题避免夸张数字，优先具体生活细节', kind: 'style', source: 'note_review', evidence_count: 2 },
      ],
      reasoning: { instructions: [], activated: ['fact-warm-home', 'fact-gentle-title'], masked: ['fact-retired-price'] },
      fact_count: 2,
      history: [
        { fact_id: 'fact-warm-home', text: '偏好暖调居家场景与低饱和胶片质感', kind: 'preference', source: 'visual_qa', evidence_count: 3 },
        { fact_id: 'fact-gentle-title', text: '标题避免夸张数字，优先具体生活细节', kind: 'style', source: 'note_review', evidence_count: 2 },
        { fact_id: 'fact-retired-price', text: '旧版预算表述，已由新事实替代', kind: 'preference', source: 'visual_qa', evidence_count: 1 },
      ],
    }
  }
  if (p.startsWith('/evaluation/result/')) {
    return { thread_id: THREAD, has_evaluation: true, evaluation_result: PENDING_REVIEW_FIXTURE.evaluation_result }
  }
  unknownPaths.add(method + ' ' + p)
  return null
}

const PAGES = {
  showcase: { route: '/', auth: false, wait: 1800, full: true },
  replay: { route: '/replay/public-lumi-home-coffee', auth: false, wait: 1800, full: true },
  login: { route: '/login', auth: false, wait: 900, full: true },
  notfound: { route: '/this-page-does-not-exist', auth: false, wait: 800, full: true },
  home: { route: '/start', auth: true, wait: 1500, full: true },
  dashboard: { route: `/dashboard/${THREAD}`, auth: true, wait: 2000, full: true, activeThread: THREAD },
  history: { route: '/history', auth: true, wait: 1700, full: true },
  historyDrafts: { route: '/history?tab=free-drafts', auth: true, wait: 1700, full: true },
  analytics: { route: '/analytics', auth: true, wait: 2200, full: true },
  evaluation: { route: '/evaluation', auth: true, wait: 1700, full: true },
  review: { route: `/review/${THREAD}`, auth: true, wait: 1700, full: true, activeThread: THREAD },
  settings: { route: '/settings', auth: true, wait: 1500, full: true },
  channelsGovernance: { route: '/settings?tab=channels-governance', auth: true, wait: 1800, full: false },
  settingsUsers: { route: '/settings?tab=console-users', auth: true, wait: 1300, full: true },
  settingsSystem: { route: '/settings?tab=system-config', auth: true, wait: 1300, full: true },
  settingsTelemetry: { route: '/settings?tab=public-ux-telemetry', auth: true, wait: 1300, full: true },
  settingsSafety: { route: '/settings?tab=safety-gates', auth: true, wait: 1300, full: true },
  settingsMaturity: { route: '/settings?tab=maturity', auth: true, wait: 1300, full: true },
  settingsAcceptance: { route: '/settings?tab=acceptance', auth: true, wait: 1300, full: true },
  help: { route: '/help', auth: true, wait: 1000, full: true },
}

const VIEWPORTS_MAP = {
  desktop: { width: 1440, height: 1000, deviceScaleFactor: 1 },
  mobile: { width: 390, height: 844, deviceScaleFactor: 1 },
}

async function run() {
  await mkdir(OUT, { recursive: true })
  const { browser, close } = await launchBloodBrowser()
  const report = []
  try {
    for (const [vpName, viewport] of Object.entries(VIEWPORTS_MAP)) {
      if (VIEWPORTS !== 'all' && VIEWPORTS !== vpName) continue
      for (const theme of THEMES) {
        const context = await browser.newContext({ viewport, deviceScaleFactor: viewport.deviceScaleFactor, colorScheme: theme, locale: 'zh-CN' })
        for (const [name, def] of Object.entries(PAGES)) {
          if (PAGE_FILTER !== 'all' && !PAGE_FILTER.split(',').includes(name)) continue
          if (vpName === 'mobile' && !['showcase', 'home', 'dashboard'].includes(name) && PAGE_FILTER === 'all') continue
          const page = await context.newPage()
          const consoleErrors = []
          page.on('console', msg => { if (msg.type() === 'error') consoleErrors.push(msg.text().slice(0, 240)) })
          page.on('pageerror', err => consoleErrors.push('PAGEERROR ' + err.message.slice(0, 240)))
          // Keep the realtime channel open in fixture mode so the connection
          // pill does not cover screenshots while reviewing layout.
          if (def.auth && typeof page.routeWebSocket === 'function') {
            await page.routeWebSocket('**/ws', (ws) => {
              ws.onMessage(() => {})
            })
          }
          await page.addInitScript(({ theme: nextTheme, auth, user, threadId, activeThread }) => {
            localStorage.setItem('xhs-theme-mode', nextTheme)
            localStorage.setItem('xhs_growth_onboarding', JSON.stringify({ has_completed_onboarding: true, skipped: true }))
            if (auth) {
              localStorage.setItem('auth_token', 'visual-qa-session')
              localStorage.setItem('auth_user', JSON.stringify(user))
            } else {
              localStorage.removeItem('auth_token')
              localStorage.removeItem('auth_user')
            }
            if (activeThread) {
              localStorage.setItem('activeThreadId', activeThread)
              localStorage.setItem('openTabIds', JSON.stringify([activeThread]))
              localStorage.setItem('tabLabels', JSON.stringify({ [activeThread]: '冬日治愈系客厅' }))
            }
          }, { theme, auth: def.auth, user: USER, threadId: THREAD, activeThread: def.activeThread || null })
          await page.route('**/*', async (route) => {
            const url = new URL(route.request().url())
            if (url.origin !== BASE) return route.abort()
            if (url.pathname.startsWith('/api/')) {
              const data = apiFixture(url.pathname, route.request().method())
              return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(ok(data)) })
            }
            return route.continue()
          })
          let failure = null
          try {
            await page.goto(BASE + def.route, { waitUntil: 'domcontentloaded', timeout: 30000 })
            await page.waitForTimeout(def.wait)
            if (SCROLL_Y > 0) {
              await page.evaluate((y) => {
                const main = document.getElementById('main-content')
                if (main && main.scrollHeight > main.clientHeight + 4) main.scrollTo(0, y)
                else window.scrollTo(0, y)
              }, SCROLL_Y)
              await page.waitForTimeout(350)
            }
            const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
            const file = resolve(OUT, `${TAG}-${name}-${theme}${vpName === 'desktop' ? '' : `-${vpName}`}${SCROLL_Y > 0 ? `-s${SCROLL_Y}` : ''}.png`)
            await page.screenshot({ path: file, fullPage: def.full })
            report.push({ name, theme, viewport: vpName, route: def.route, file, overflow, title: await page.title(), charCount: (await page.locator('body').innerText()).length, consoleErrors: consoleErrors.slice(0, 6) })
            console.log(`✓ ${name} ${theme} ${vpName} overflow=${overflow} errors=${consoleErrors.length}`)
          } catch (error) {
            failure = String(error)
            console.error(`✗ ${name} ${theme} ${vpName}: ${failure}`)
            report.push({ name, theme, viewport: vpName, error: failure })
          }
          await page.close()
        }
        await context.close()
      }
    }
  } finally {
    await close()
  }
  await writeFile(resolve(OUT, `${TAG}-report.json`), JSON.stringify({ base: BASE, unknownPaths: [...unknownPaths], report }, null, 2))
  console.log(`Report: ${resolve(OUT, `${TAG}-report.json`)}`)
  if (unknownPaths.size) console.log('Unmocked API paths:', [...unknownPaths].join(', '))
}

const isMainModule = Boolean(process.argv[1]) && resolve(process.argv[1]) === fileURLToPath(import.meta.url)
if (isMainModule) {
  run().catch(error => { console.error(error); process.exitCode = 1 })
}

export { BASE, USER, THREAD, PAGES, apiFixture, ok }
