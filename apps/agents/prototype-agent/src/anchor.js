/**
 * 原型并发生成的端归类、锚点页选取与骨架提取工具。
 */

const _AUTH_PAGE_RE =
  /登录|注册|找回密码|忘记密码|login|register|signin|signup/i

export function channelForPageId(pageId) {
  const prefix = String(pageId || '')
    .trim()
    .slice(0, 1)
    .toUpperCase()
  if (prefix === 'M') return 'mobile'
  if (prefix === 'C') return 'screen'
  return 'admin'
}

export function extractAnchorSkeleton(html, maxLength = 2400) {
  const raw = String(html || '')
  if (!raw.trim()) return ''
  const cleaned = raw
    .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, '')
    .replace(/<style\b[^>]*>[\s\S]*?<\/style>/gi, '')
    .replace(/<tbody\b([^>]*)>([\s\S]*?)<\/tbody>/gi, (_match, attrs, body) => {
      const firstRow = body.match(/<tr\b[^>]*>[\s\S]*?<\/tr>/i)
      return firstRow
        ? `<tbody${attrs}>${firstRow[0]}</tbody>`
        : `<tbody${attrs}></tbody>`
    })
    .replace(/\s+/g, ' ')
    .trim()
  return cleaned.length > maxLength ? cleaned.slice(0, maxLength) : cleaned
}

function isAnchorExcluded(item) {
  if (item && typeof item === 'object' && item.navHidden === true) return true
  const title =
    typeof item === 'object'
      ? String(item?.meta?.title || item?.title || item?.name || '')
      : ''
  return Boolean(title && _AUTH_PAGE_RE.test(title))
}

/**
 * 在同端页面列表中选取首个非登录/非隐藏主业务页作为视觉锚点，
 * 避免把登录页结构当成其余业务页的布局骨架。
 */
export function pickAnchorIndex(items = []) {
  if (!Array.isArray(items) || items.length === 0) return -1
  return Math.max(
    items.findIndex((item) => !isAnchorExcluded(item)),
    0,
  )
}

/**
 * 按 channel（admin / mobile / screen / kiosk）分组，
 * 每端优先选第 1 个主业务页作为锚点页 anchors，其余页面保留原顺序归入 rest。
 */
export function splitAnchorAndRest(approvedPages = []) {
  const buckets = new Map()
  const entries = []
  for (let i = 0; i < (approvedPages || []).length; i += 1) {
    const item = approvedPages[i]
    const pageId =
      typeof item === 'string' ? item.trim() : String(item?.id || '').trim()
    if (!pageId) continue
    const rawChannel =
      typeof item === 'object' && item?.channel
        ? String(item.channel).trim().toLowerCase()
        : ''
    const channel =
      rawChannel === 'admin' ||
      rawChannel === 'mobile' ||
      rawChannel === 'screen'
        ? rawChannel
        : channelForPageId(pageId)
    const entry = { item, index: entries.length }
    entries.push(entry)
    if (!buckets.has(channel)) buckets.set(channel, [])
    buckets.get(channel).push(entry)
  }
  const anchorIndices = new Set()
  const anchors = []
  for (const bucketEntries of buckets.values()) {
    const localIdx = pickAnchorIndex(bucketEntries.map((e) => e.item))
    const picked = bucketEntries[localIdx]
    if (picked) {
      anchorIndices.add(picked.index)
      anchors.push(picked.item)
    }
  }
  const rest = entries
    .filter((entry) => !anchorIndices.has(entry.index))
    .map((entry) => entry.item)
  return { anchors, rest }
}
