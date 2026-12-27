/**
 * Product niches are stored and sent to the API as canonical Chinese values
 * (see `KNOWN_NICHES` / `SELECTABLE_NICHES`). UI copy translates the known
 * taxonomy for display only; custom/unknown values pass through unchanged.
 */
export const NICHE_TRANSLATION_KEYS: Record<string, string> = {
  母婴: 'home.form.niches.baby',
  美妆: 'home.form.niches.beauty',
  穿搭: 'home.form.niches.fashion',
  美食: 'home.form.niches.food',
  家居: 'home.form.niches.homeDecor',
  健身: 'home.form.niches.fitness',
  旅行: 'home.form.niches.travel',
  数码: 'home.form.niches.tech',
  宠物: 'home.form.niches.pets',
  知识: 'home.form.niches.knowledge',
  医疗: 'home.form.niches.medical',
  医美: 'home.form.niches.aesthetic',
  金融: 'home.form.niches.finance',
  投资: 'home.form.niches.invest',
  // Stored aliases occasionally returned by older accounts.
  护肤美妆: 'home.form.niches.beauty',
  药品: 'home.form.niches.medical',
  保健: 'home.form.niches.health',
}

export function nicheTranslationKey(value?: string | null): string | null {
  const key = value?.trim()
  return key ? NICHE_TRANSLATION_KEYS[key] || null : null
}

export function localizeNiche(
  value: string | null | undefined,
  t: (key: string) => string,
): string {
  if (!value) return ''
  const key = nicheTranslationKey(value)
  return key ? t(key) : value
}
