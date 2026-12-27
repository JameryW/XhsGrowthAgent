/**
 * A few built-in governance texts come from the backend as canonical Chinese
 * strings (the acceptance sign-off board and its chase notes). They are not
 * user-generated content, so the English UI provides reviewed translations by
 * exact source phrase; unknown/free-form values pass through unchanged.
 */
const BUILTIN_EN: Record<string, string> = {
  // Gate titles — production sign-off board and compact QA fixtures.
  三档明暗主题人工走查: 'Manual walkthrough across three tiers and light/dark themes',
  三档走查: 'Three-tier walkthrough',
  '严格 live 空态': 'Strict live empty state',
  严格空态: 'Strict empty state',
  真实漏斗埋点验收: 'Real-funnel telemetry sign-off',
  发布权限复核: 'Publish permission review',
  '发布方 Lighthouse / 截图归档验收': 'Release-owner Lighthouse and screenshot archive sign-off',
  '方向 1 before/after 产品复核': 'Track 1 before/after product review',
  轻模型路由样本质量评审: 'Light-model route sample quality review',
  '漏斗埋点验收（与 G3 共用）': 'Funnel telemetry sign-off (shared with G3)',
  '单窗口 runtime baseline 的 SLO 效力': 'SLO validity of the single-window runtime baseline',
  // Owners.
  'release owner / 发布方': 'Release owner / publisher',
  发布方: 'Publisher',
  '运营（埋点 owner）': 'Operations (telemetry owner)',
  产品: 'Product',
  '产品/内容 owner': 'Product / content owner',
  'release owner': 'Release owner',
  // Conclusions and chase notes.
  三档流程实测通过: 'Three-tier workflow walkthrough passed',
  空态复审: 'Empty-state re-review',
  补齐人工签收: 'Complete human sign-off',
  '发布方/release owner 复审：三档×双主题人工走查是否仍需补签，或书面续豁免。': 'Publisher / release owner to review: decide whether the manual three-tier × dual-theme walkthrough still needs sign-off, or grant a written waiver extension.',
  '发布方提供无批准 case 环境跑严格空态，或书面接受「1 条已批准 case」为正式状态。': 'Publisher to provide a zero-approved-case environment for the strict empty-state check, or accept in writing that one approved case is the official state.',
  '运营确认 public_ux_events 漏斗口径与报表一致，或给出修正清单。': 'Operations to confirm the public_ux_events funnel semantics match the report, or provide a correction list.',
  '发布方接受隔离 Lighthouse/截图为基线，或指定公网 URL 重跑。': 'Publisher to accept the isolated Lighthouse/screenshot baseline, or specify a public URL for a re-run.',
  '产品确认重建容器对照可接受，或要求补采历史线上日志。': 'Product to accept the rebuilt-container comparison, or request additional historical production logs.',
  '产品/内容 owner 评审路由样本质量，并决定 POLISH 输出预算是否收紧。': 'Product / content owner to review routing sample quality and decide whether to tighten the POLISH output budget.',
  '与 G3 同一催办：运营确认漏斗口径或给出修正清单。': 'Same follow-up as G3: operations to confirm funnel semantics or provide a correction list.',
  'release owner 接受单窗口 baseline 为正式 SLO，或指定延长期限/指标后重采。': 'Release owner to accept the single-window baseline as the official SLO, or set an extended period/metric for a re-run.',
  // Production waiver summary.
  '仓库 owner 豁免 G1–G8 签字要求以继续推进；签字表留空即为证据。这不是门槛通过，是风险接受。waived_risk_accepted ≠ passed。': 'The repository owner waived the G1–G8 sign-off requirement to move forward; blank sign-off fields are the evidence. This is risk acceptance, not a gate pass. waived_risk_accepted ≠ passed.',
}

// Normalize harmless whitespace variants in backend prose.
function normalizeBuiltinKey(value: string): string {
  return value.trim().replace(/\s+/g, ' ')
}

const NORMALIZED_EN = new Map(
  Object.entries(BUILTIN_EN).map(([source, target]) => [normalizeBuiltinKey(source), target]),
)

export function localizeBuiltinText(value: string | null | undefined, locale: string): string {
  if (!value) return ''
  if (!locale.toLowerCase().startsWith('en')) return value
  return NORMALIZED_EN.get(normalizeBuiltinKey(value)) || value
}
