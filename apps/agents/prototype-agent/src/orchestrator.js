/**
 * 两阶段原型生成编排器：主题先行 + 有限并发逐页生成 + 顺序汇总 config.js。
 *
 * 优势：
 * - 单次工具调用只输出 1 页 HTML（3k–4.5k tokens），彻底避免 11 页撞穿 maxTokens；
 * - 共享 theme.css 先行落盘并注入每页上下文，确保多页视觉统一、千项目千面；
 * - 并发期间每页独立写 pages/<channel>/<slug>.html（updateConfig=false），
 *   全部完成后统一调 finalize_config 按 approvedPages 顺序写 config.js，绝不写脏；
 * - 单页失败独立重试（最多 1 次），不连累已成功页面。
 */

import { PI_AGENT_DIR } from '../../shared/src/config.js'
import { getIntOrFallback } from '../../shared/src/guard-rules.js'
import { readAgentSkillDigest } from '../../shared/src/skills-loader.js'
import {
  attachConsoleTrace,
  createPrototypeSession,
  runFailure,
} from './session.js'
import {
  buildComponentsJs,
  buildThemeCss,
  COMPONENTS_CATALOG,
  extractSeedData,
  pickIndustryPalette,
} from './theme-seed.js'
import {
  callBridge,
  createBridgeTools,
  createPersistentBridge,
} from './tools.js'

const MAX_PAGE_RETRIES = 1
const MAX_TRANSIENT_RETRIES = 2

export function agentIdForPage(pageId, rawChannel = '') {
  const ch = String(rawChannel || '')
    .trim()
    .toLowerCase()
  const resolved = ch || channelForPageId(pageId)
  if (resolved === 'mobile') return 'prototype-mobile-agent'
  if (resolved === 'screen') return 'prototype-screen-agent'
  return 'prototype-admin-agent'
}

function isTransientError(msg) {
  return /429|rate limit|too many requests|5\d\d|timeout|timed out|single_page_timeout|单页生成超过|overloaded|fetch failed|econn/i.test(
    String(msg || ''),
  )
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

function createSemaphore(limit) {
  let active = 0
  const waiters = []
  const acquire = () => {
    if (active < limit) {
      active += 1
      return Promise.resolve()
    }
    return new Promise((resolve) => waiters.push(resolve))
  }
  const release = () => {
    const next = waiters.shift()
    if (next) next()
    else active = Math.max(0, active - 1)
  }
  return {
    async run(fn) {
      await acquire()
      try {
        return await fn()
      } finally {
        release()
      }
    },
  }
}

export function skillForPageId(pageId) {
  const prefix = String(pageId || '')
    .trim()
    .slice(0, 1)
    .toUpperCase()
  if (prefix === 'M') return 'ui-mobile'
  if (prefix === 'C') return 'ui-screen'
  return 'ui-admin'
}

export function channelForPageId(pageId) {
  const prefix = String(pageId || '')
    .trim()
    .slice(0, 1)
    .toUpperCase()
  if (prefix === 'M') return 'mobile'
  if (prefix === 'C') return 'screen'
  return 'admin'
}

function skillForChannel(channel, pageId) {
  const ch = String(channel || '')
    .trim()
    .toLowerCase()
  if (ch === 'mobile') return 'ui-mobile'
  if (ch === 'screen') return 'ui-screen'
  if (ch === 'admin') return 'ui-admin'
  return skillForPageId(pageId)
}

function channelKeywords(channel) {
  if (channel === 'mobile')
    return ['移动', '小程序', 'h5', 'app', '手机', 'client', 'mobile']
  if (channel === 'screen')
    return ['大屏', '驾驶舱', '可视化', '看板', 'screen']
  return ['后台', '管理', 'pc', 'web', '运营', '工作台', 'admin']
}

/**
 * 为单个页面裁剪需求明细与提示词体积：只保留与当前页面模块/端/标题匹配的条目，
 * 去掉已确认范围冗余尾注及其他页长清单，平均减少约 40%~60% 单页输入上下文。
 */
export function slicePromptForPage(
  prompt,
  { id = '', title = '', module = '', channel = '' } = {},
) {
  const raw = String(prompt || '').trim()
  if (!raw) return ''
  const withoutScopeTrailer = raw
    .replace(/\n*已确认生成范围（页：[\s\S]*$/, '')
    .trim()
  const lines = withoutScopeTrailer.split('\n')
  const reqHeaderIdx = lines.findIndex((l) =>
    l.startsWith('已纳入项目需求明细'),
  )
  const modText = String(module || '').trim()
  const titleTokens = (
    String(title || '').match(/[\u4e00-\u9fa5A-Za-z0-9]{2,}/g) || []
  ).filter((tok) => tok !== id && tok.length >= 2)
  const chKeys = channelKeywords(channel)

  const keepBriefLines = []
  const reqRows = []
  let inReqBlock = false
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i]
    if (i === reqHeaderIdx) {
      inReqBlock = true
      keepBriefLines.push(line)
      continue
    }
    if (inReqBlock) {
      if (line.startsWith('- ')) {
        reqRows.push(line)
        continue
      }
      if (line.trim() === '' || /^(?:挂载|所属|业务)/.test(line)) {
        inReqBlock = false
      }
    }
    // 其他页清单已有全站 allPagesText 承接，不在这里重复塞
    const pageBullet = line.match(/^\s*-\s*\[([AMCT]\d{2})\]/)
    if (pageBullet && id && pageBullet[1] !== id) continue
    keepBriefLines.push(line)
  }

  if (reqRows.length === 0) return keepBriefLines.join('\n').trim()

  const scored = reqRows.map((row) => {
    const lower = row.toLowerCase()
    let score = 0
    if (modText && row.includes(modText)) score += 4
    if (titleTokens.some((tok) => row.includes(tok))) score += 3
    if (chKeys.some((k) => lower.includes(k))) score += 1
    return { row, score }
  })
  scored.sort((a, b) => b.score - a.score)
  const matched = scored.filter((item) => item.score >= 2).slice(0, 10)
  const picked = (
    matched.length >= 3 ? matched : scored.slice(0, Math.min(8, reqRows.length))
  ).map((item) => item.row)

  const out = []
  for (const line of keepBriefLines) {
    out.push(line)
    if (line.startsWith('已纳入项目需求明细')) {
      out.push(...picked)
    }
  }
  return out.join('\n').trim()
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

/**
 * 按 channel（admin / mobile / screen / kiosk）分组，
 * 每端第 1 页作为锚点页 anchors，其余页面保留原顺序归入 rest。
 */
export function splitAnchorAndRest(approvedPages = []) {
  const anchors = []
  const rest = []
  const seenChannels = new Set()
  for (const item of approvedPages || []) {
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
    if (!seenChannels.has(channel)) {
      seenChannels.add(channel)
      anchors.push(item)
    } else {
      rest.push(item)
    }
  }
  return { anchors, rest }
}

function escapeRegExp(text) {
  return String(text || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

/** 从项目提示词中提取目标页 ID 对应的具体行描述（标题、模块、功能点）。 */
function extractPageHint(prompt, pageId) {
  const escaped = escapeRegExp(pageId)
  const lines = String(prompt || '').split('\n')
  const matched = lines.filter((line) =>
    new RegExp(`(?:^|[\\[\\s])${escaped}(?:[\\]\\s：:]|$)`).test(line),
  )
  return matched.join('\n').trim()
}

/** 从提示词行中提取页面元信息（title / module / channel），供逐页状态事件使用。 */
function extractPageMeta(prompt, pageId) {
  const hint = extractPageHint(prompt, pageId)
  const channel = channelForPageId(pageId)
  if (!hint) return { title: pageId, module: '', channel }
  const escaped = escapeRegExp(pageId)
  const bracketMatch = hint.match(
    new RegExp(
      `\\[${escaped}\\]\\s*([^（(|｜\\n]+?)(?:（[^）]*?模块：([^）·\\n]+)）|\\s*$|｜)`,
    ),
  )
  if (bracketMatch) {
    return {
      title: bracketMatch[1].trim() || pageId,
      module: (bracketMatch[2] || '').trim(),
      channel,
    }
  }
  const plainMatch = hint.match(
    new RegExp(`^\\s*${escaped}\\s+(\\S+)(?:\\s+(\\S+))?`),
  )
  if (plainMatch) {
    return {
      title: plainMatch[1].trim() || pageId,
      module: (plainMatch[2] || '').trim(),
      channel,
    }
  }
  return { title: pageId, module: '', channel }
}

/**
 * 读项目记忆（范围红线/既定决策/豁免）；桥接失败时返回 null，静默跳过注入。
 */
async function readProjectMemories(options, bridgeCall) {
  try {
    const result = await (
      bridgeCall || ((p) => callBridge(p, { pythonPath: options.python }))
    )({
      action: 'read_project_memories',
    })
    if (!result.ok) return null
    return result.data?.catalog || null
  } catch {
    return null
  }
}

/** 把记忆目录整理成给模型的「红线与既定决策」提示段；无内容返回空串。 */
export function buildMemoryGuardSection(memoryCatalog) {
  if (!memoryCatalog || typeof memoryCatalog !== 'object') return ''
  const pinned = memoryCatalog.l0_pinned || {}
  const lines = []
  if (pinned.profile?.content)
    lines.push(`- 项目档案：${pinned.profile.content}`)
  for (const item of pinned.exclusions || []) {
    lines.push(
      `- 范围红线（本期明确不做，严禁画进页面）：${item.title ? item.title + '：' : ''}${item.content}`,
    )
  }
  for (const item of pinned.waivers || []) {
    lines.push(
      `- 已知悉豁免（客户已确认接受，不再呈现为缺口）：${item.title ? item.title + '：' : ''}${item.content}`,
    )
  }
  for (const row of memoryCatalog.l1_directory || []) {
    if (row.category === 'decision' && row.title) {
      lines.push(`- 已拍板决策：${row.title}`)
    }
  }
  if (!lines.length) return ''
  return [
    '项目范围红线与既定决策（服务端已确认生效，必须严守）：',
    ...lines,
    '',
  ].join('\n')
}

/** 读当前原型的共享主题 CSS；落盘目录由桥接层按服务端注入的原型 id 推导。 */
async function readThemeCss(options, bridgeCall) {
  const result = await (
    bridgeCall || ((p) => callBridge(p, { pythonPath: options.python }))
  )({
    action: 'read_theme',
  })
  return result.ok ? String(result.data?.css || '') : ''
}

/** 读当前原型的共用组件目录使用手册（供单页并发 worker 复用 ProtoKit）。 */
async function readComponentsGuide(options, bridgeCall) {
  const result = await (
    bridgeCall || ((p) => callBridge(p, { pythonPath: options.python }))
  )({
    action: 'read_components',
  })
  return result.ok ? String(result.data?.guide || '') : ''
}

function writeStructured(line) {
  process.stdout.write(`${line}\n`)
}

/**
 * 阶段一（模板直出）：不消耗大模型整轮对话，直接根据行业色板落盘 theme.css 与 window.ProtoKit。
 */
async function runThemeStage(options, targetSkills, bridgeCall) {
  const palette = pickIndustryPalette(options.name, options.prompt)
  const seedData = extractSeedData(
    options.name,
    options.prompt,
    palette.industry,
  )
  const css = buildThemeCss(palette)
  const js = buildComponentsJs(options.name, seedData)
  const invoke =
    bridgeCall || ((p) => callBridge(p, { pythonPath: options.python }))

  const themeRes = await invoke({
    action: 'write_theme',
    planApproved: true,
    name: options.name || '未命名原型',
    themeName: palette.themeName,
    industry: palette.industry,
    css,
  })
  if (!themeRes.ok) {
    throw new Error(`初始化主题样式失败：${themeRes.error || '未知错误'}`)
  }

  const compRes = await invoke({
    action: 'write_components',
    planApproved: true,
    js,
    components: COMPONENTS_CATALOG,
    dataKeys: Object.keys(seedData),
    notes: `${palette.themeName}基础交互底座`,
  })
  if (!compRes.ok) {
    throw new Error(`初始化共用组件失败：${compRes.error || '未知错误'}`)
  }

  if (process.env.PROTOTYPE_AGENT_STRUCTURED === '1') {
    writeStructured(
      `@@SKILLS_LOADED@@${JSON.stringify({ available: targetSkills, custom: [] })}`,
    )
    writeStructured(
      `@@COMPONENTS_READY@@${JSON.stringify({
        count: COMPONENTS_CATALOG.length,
        components: COMPONENTS_CATALOG,
      })}`,
    )
  }
  return {
    sessionSnapshot: null,
  }
}

async function readPageHtmlFromBridge(options, pageId, bridgeCall) {
  const result = await (
    bridgeCall || ((p) => callBridge(p, { pythonPath: options.python }))
  )({
    action: 'read_page',
    pageId,
  })
  return result.ok ? String(result.data?.html || '') : ''
}

export async function promptWithTimeout(session, promptText, timeoutMs) {
  let timer = null
  try {
    await Promise.race([
      session.prompt(promptText),
      new Promise((_resolve, reject) => {
        timer = setTimeout(() => {
          void Promise.resolve(session?.abort?.()).catch(() => {})
          reject(
            new Error(
              `SINGLE_PAGE_TIMEOUT: 单页生成超过 ${Math.round(timeoutMs / 1000)} 秒未完成`,
            ),
          )
        }, timeoutMs)
      }),
    ])
  } finally {
    if (timer) clearTimeout(timer)
  }
}

/**
 * 单页 worker：按页面业务端路由到对应专职智能体（移动/后台/大屏），
 * 独立轻量会话写 1 页高保真 HTML（含单页超时、普通纠错重试与网关限流退避重试）。
 */
async function generateSinglePage({
  options,
  pageId,
  channel: explicitChannel = '',
  themeCss,
  componentsGuide = '',
  allPagesText,
  anchorSkeleton = '',
  sessionSnapshot = null,
  bridgeCall = null,
  onSuccess,
}) {
  const channel = explicitChannel || channelForPageId(pageId)
  const pageSkill = skillForChannel(channel, pageId)
  const agentId = agentIdForPage(pageId, channel)
  const meta = extractPageMeta(options.prompt, pageId)
  const pageHint = extractPageHint(options.prompt, pageId)
  const pageBrief = slicePromptForPage(options.prompt, {
    id: pageId,
    title: meta.title,
    module: meta.module,
    channel,
  })
  const configuredTimeoutMs =
    Math.max(15, getIntOrFallback('prototype.pageTimeoutSeconds', 85)) * 1000
  const pageTimeoutMs = Math.max(
    15_000,
    Number(options.pageTimeoutMs) || configuredTimeoutMs,
  )
  const knownPageIds = (options.approvedPages || [pageId])
    .map((item) =>
      typeof item === 'string' ? item.trim() : String(item?.id || '').trim(),
    )
    .filter(Boolean)
  const forkedFromTheme =
    Array.isArray(sessionSnapshot) && sessionSnapshot.length > 0
  let lastError = ''
  let lastMeta = { agentId, model: '', thinkingLevel: '' }
  let transientRetries = 0
  let normalRetries = 0

  while (true) {
    const attempt = transientRetries + normalRetries
    const inlineDigest = readAgentSkillDigest(agentId, {
      aiConfigDir: PI_AGENT_DIR,
    })
    const baseTools = createBridgeTools({
      bridge: bridgeCall || undefined,
      pythonPath: options.python,
      agentId,
      allowWrite: true,
      planApproved: true,
      approvedEndpoints: options.approvedEndpoints,
      approvedPages: [pageId],
      knownPages: knownPageIds.length ? knownPageIds : [pageId],
      lockedPages: options.lockedPages,
      updateConfig: false,
      onlyTools: inlineDigest ? ['write_page'] : ['read', 'write_page'],
    })

    let writtenData = null
    let writtenHtml = ''
    let toolError = ''

    const tools = baseTools.map((item) =>
      item.name === 'write_page'
        ? {
            ...item,
            execute: async (callId, params) => {
              const res = await item.execute(callId, params)
              const details = res?.details
              if (details?.ok && details?.data) {
                writtenData = details.data
                if (typeof params?.html === 'string' && params.html.trim()) {
                  writtenHtml = params.html
                }
              } else if (details?.error) {
                toolError = String(details.error)
              }
              return res
            },
          }
        : item,
    )

    const session = await createPrototypeSession({
      tools,
      agentId,
      model: options.model,
      thinkingLevel: options.thinking,
      defaultThinkingFallback: 'medium',
      inlineSkills: Boolean(inlineDigest),
      sessionSnapshot: forkedFromTheme ? sessionSnapshot : null,
    })
    lastMeta = session.__resolvedAgentMeta || lastMeta

    if (!options.quiet) {
      attachConsoleTrace(session, (chunk) => process.stdout.write(chunk), {
        emitLoadedSkills: false,
        emitPageWritten: false,
        quietText: true,
        heartbeatLabel: pageId,
        onToolResult: (name, details) => {
          if (name === 'write_page') {
            if (details?.ok && details?.data && !writtenData) {
              writtenData = details.data
            } else if (details?.error && !toolError) {
              toolError = String(details.error)
            }
          }
        },
      })
    }

    const refHint =
      pageSkill === 'ui-admin'
        ? 'ui-admin/v1/SKILL.md、ui-admin/v1/references/page-rules.md 与 ui-media/v1/SKILL.md'
        : pageSkill === 'ui-mobile'
          ? 'ui-mobile/v1/SKILL.md、ui-mobile/v1/references/mobile-rules.md 与 ui-media/v1/SKILL.md'
          : `${pageSkill}/v1/SKILL.md 与 ui-media/v1/SKILL.md`

    const pagePrompt = [
      `目标页面：${pageId}（业务端：${channel}）`,
      `项目名称：${options.name || '未命名原型'}`,
      `全站已规划页面清单：\n${allPagesText}`,
      pageHint ? `本页重点描述：\n${pageHint}` : '',
      !forkedFromTheme && options.memoryGuard ? options.memoryGuard : '',
      !forkedFromTheme && pageBrief ? `本页关联需求背景：\n${pageBrief}` : '',
      !forkedFromTheme && themeCss
        ? `项目共享主题样式（服务端会自动内联到页面 <head>，请严格复用其中圆角 --radius-* 与组件变量）：\n\`\`\`css\n${themeCss.slice(0, 12000)}\n\`\`\``
        : '',
      !forkedFromTheme && componentsGuide
        ? `项目共享组件包与统一演示数据（服务端会自动内联到 <head>，优先复用，不要重造组件或另造冲突演示数据）：\n${componentsGuide.slice(0, 6000)}`
        : '',
      anchorSkeleton
        ? `同端锚点页结构骨架参考（请严格沿用同端锚点页的布局骨架、卡片/表格/表单类名与视觉节奏，仅替换为本页真实业务内容与数据）：\n\`\`\`html\n${anchorSkeleton}\n\`\`\``
        : '',
      attempt > 0 && lastError
        ? `上次生成失败原因：${lastError}\n请针对该错误彻底修正后重新调用 write_page。`
        : '',
      !forkedFromTheme && inlineDigest
        ? `端视觉规范：\n${inlineDigest}`
        : !forkedFromTheme
          ? `未内联端规范时，先调 read 读取 ${refHint}。`
          : '',
      `请依据系统提示词生成页面 ${pageId} 并调用 write_page。`,
    ]
      .filter(Boolean)
      .join('\n\n')

    try {
      await promptWithTimeout(session, pagePrompt, pageTimeoutMs)
      const failure = runFailure(session)
      if (writtenData) {
        const html =
          writtenHtml ||
          (await readPageHtmlFromBridge(options, pageId, bridgeCall))
        const enriched = {
          ...writtenData,
          agentId: lastMeta.agentId,
          model: lastMeta.model,
          thinkingLevel: lastMeta.thinkingLevel || '',
        }
        onSuccess(enriched, html)
        return { data: enriched, html }
      }
      lastError = toolError || failure || `模型未成功调用 write_page(${pageId})`
    } catch (err) {
      lastError = err instanceof Error ? err.message : String(err)
    } finally {
      session.dispose()
    }

    if (
      isTransientError(lastError) &&
      transientRetries < MAX_TRANSIENT_RETRIES
    ) {
      transientRetries += 1
      await sleep(700 + Math.floor(Math.random() * 900))
      continue
    }
    if (normalRetries < MAX_PAGE_RETRIES) {
      normalRetries += 1
      continue
    }
    break
  }

  const finalErr = new Error(`页面 ${pageId} 生成失败：${lastError}`)
  finalErr.agentMeta = lastMeta
  throw finalErr
}

function resolvePageItem(raw, prompt) {
  const pageId =
    typeof raw === 'string' ? raw.trim() : String(raw?.id || '').trim()
  const rawChannel =
    typeof raw === 'object' && raw?.channel
      ? String(raw.channel).trim().toLowerCase()
      : ''
  const meta = extractPageMeta(prompt, pageId)
  const channel =
    rawChannel === 'admin' || rawChannel === 'mobile' || rawChannel === 'screen'
      ? rawChannel
      : meta.channel
  return { pageId, channel, meta }
}

/**
 * 执行并发生成：主题/底座直出 + 按端独立流水线（锚点完成立即扇出同端其余页，消除跨端互等）
 * + 汇总 config.js（部分失败时保留已成页路由后再上抛失败供服务端部分落盘）。
 */
export async function runConcurrentGeneration(options) {
  const rawApproved = options.approvedPages || []
  const resolvedItems = rawApproved
    .map((item) => resolvePageItem(item, options.prompt))
    .filter((item) => item.pageId)
  const approvedIds = resolvedItems.map((item) => item.pageId)
  const deps = options._deps || {}
  const usePersistent = !options._deps
  const bridgeCallTimeoutMs =
    Math.max(5, getIntOrFallback('prototype.bridgeCallTimeoutSeconds', 30)) *
    1000
  const persistentBridge = usePersistent
    ? createPersistentBridge({
        pythonPath: options.python,
        callTimeoutMs: bridgeCallTimeoutMs,
      })
    : null
  const bridgeCall = persistentBridge ? persistentBridge.call : null
  const runTheme =
    deps.runThemeStage ||
    ((opts, skills) => runThemeStage(opts, skills, bridgeCall))
  const loadTheme =
    deps.readThemeCss || ((opts) => readThemeCss(opts, bridgeCall))
  const loadComponentsGuide =
    deps.readComponentsGuide ||
    ((opts) => readComponentsGuide(opts, bridgeCall))
  const runSinglePage = deps.generateSinglePage || generateSinglePage
  const finalize =
    deps.finalizeConfig ||
    ((payload) =>
      bridgeCall
        ? bridgeCall(payload)
        : callBridge(payload, { pythonPath: options.python }))
  const emit = deps.writeStructured || writeStructured

  try {
    const targetSkills = [
      ...new Set(
        resolvedItems.map((item) => skillForChannel(item.channel, item.pageId)),
      ),
    ]
    const memoryCatalog = deps.readProjectMemories
      ? await deps.readProjectMemories(options)
      : await readProjectMemories(options, bridgeCall)
    const memoryGuard = buildMemoryGuardSection(memoryCatalog)
    if (memoryGuard)
      emit('[stage] 已注入项目范围红线与既定决策（生成全程严守）')
    const optionsWithMemory = {
      ...options,
      approvedPages: approvedIds,
      memoryGuard,
    }
    const existingTheme = await loadTheme(options)
    const reuseTheme = Boolean(existingTheme) && approvedIds.length === 1

    let themeSessionSnapshot = null
    if (!reuseTheme) {
      emit(
        `[stage] 正在生成项目共享视觉主题与共用组件包（${targetSkills.join(', ')}）…`,
      )
      const themeResult = await runTheme(optionsWithMemory, targetSkills)
      if (themeResult && typeof themeResult === 'object') {
        themeSessionSnapshot = themeResult.sessionSnapshot || null
      }
    } else {
      emit('[stage] 复用项目已有共享主题与共用组件包，开始单页补画…')
      if (process.env.PROTOTYPE_AGENT_STRUCTURED === '1') {
        emit(
          `@@SKILLS_LOADED@@${JSON.stringify({ available: targetSkills, custom: [] })}`,
        )
      }
    }

    const themeCss = await loadTheme(options)
    const componentsGuide = await loadComponentsGuide(options)
    const configuredConc = getIntOrFallback('prototype.pageConcurrency', 5)
    const concurrency = Math.max(
      1,
      Math.min(
        Number(options.concurrency) || configuredConc,
        8,
        approvedIds.length,
      ),
    )
    const { anchors } = splitAnchorAndRest(
      resolvedItems.map((x) => ({ id: x.pageId, channel: x.channel })),
    )
    const forkNote = themeSessionSnapshot
      ? '，基于阶段 1 会话分支复用上下文'
      : ''
    emit(
      `[stage] 开始生成 ${approvedIds.length} 个高保真页面（锚点 ${anchors.length} 页先行，并发度 ${concurrency}${forkNote}）…`,
    )

    const allPagesText = approvedIds
      .map((pid) => extractPageHint(options.prompt, pid) || `- [${pid}]`)
      .join('\n')

    const collectedRoutes = []
    let completedCount = 0
    const errors = []
    const failedPageIds = []

    const runPageTask = async (pageItem, anchorSkeleton) => {
      const { pageId, channel, meta } = pageItem
      const agentId = agentIdForPage(pageId, channel)
      if (process.env.PROTOTYPE_AGENT_STRUCTURED === '1') {
        emit(
          `@@PAGE_STARTED@@${JSON.stringify({
            id: pageId,
            title: meta.title,
            module: meta.module,
            channel,
            agentId,
          })}`,
        )
      }
      emit(
        `[page] 正在生成 ${pageId}${meta.title && meta.title !== pageId ? ` ${meta.title}` : ''}…`,
      )

      let pageHtml = ''
      try {
        const result = await runSinglePage({
          options: optionsWithMemory,
          pageId,
          channel,
          themeCss,
          componentsGuide,
          allPagesText,
          anchorSkeleton,
          sessionSnapshot: themeSessionSnapshot,
          bridgeCall,
          onSuccess: (data, html) => {
            completedCount += 1
            if (typeof html === 'string' && html) pageHtml = html
            if (data?.route) collectedRoutes.push(data.route)
            if (process.env.PROTOTYPE_AGENT_STRUCTURED === '1') {
              emit(
                `@@PAGE_WRITTEN@@${JSON.stringify({
                  id: data.id,
                  title: data.title,
                  channel: data.channel,
                  module: data.module,
                  htmlBytes: data.htmlBytes,
                  regions: data.regions,
                  warnings: data.warnings || [],
                  agentId: data.agentId || agentId,
                  model: data.model || '',
                  thinkingLevel: data.thinkingLevel || '',
                  index: completedCount,
                  total: approvedIds.length,
                })}`,
              )
            }
            emit(
              `[page] (${completedCount}/${approvedIds.length}) 已完成 ${data.id} ${data.title}`,
            )
          },
        })
        const finalHtml =
          pageHtml || (typeof result?.html === 'string' ? result.html : '')
        return { ok: true, channel, html: finalHtml }
      } catch (err) {
        const errMsg = err instanceof Error ? err.message : String(err)
        const errMeta = err && typeof err === 'object' ? err.agentMeta : null
        if (process.env.PROTOTYPE_AGENT_STRUCTURED === '1') {
          emit(
            `@@PAGE_FAILED@@${JSON.stringify({
              id: pageId,
              title: meta.title,
              module: meta.module,
              channel,
              agentId: errMeta?.agentId || agentId,
              model: errMeta?.model || '',
              thinkingLevel: errMeta?.thinkingLevel || '',
              error: errMsg,
            })}`,
          )
        }
        emit(`[page] 生成失败 ${pageId}：${errMsg}`)
        failedPageIds.push(pageId)
        errors.push(errMsg)
        return { ok: false, channel, html: '' }
      }
    }

    // 按业务端分桶，每条端流水线共用全局信号量；同端锚点一完成立即释放该端其余页，不等待慢端
    const buckets = new Map()
    for (const item of resolvedItems) {
      if (!buckets.has(item.channel)) buckets.set(item.channel, [])
      buckets.get(item.channel).push(item)
    }
    const sem = createSemaphore(concurrency)

    await Promise.all(
      [...buckets.entries()].map(async ([_ch, items]) => {
        const [anchorItem, ...restItems] = items
        if (!anchorItem) return
        const anchorOutcome = await sem.run(() => runPageTask(anchorItem, ''))
        const skeleton =
          anchorOutcome.ok && anchorOutcome.html
            ? extractAnchorSkeleton(anchorOutcome.html)
            : ''
        if (restItems.length > 0) {
          await Promise.all(
            restItems.map((item) => sem.run(() => runPageTask(item, skeleton))),
          )
        }
      }),
    )

    if (errors.length > 0) {
      if (collectedRoutes.length > 0) {
        if (process.env.PROTOTYPE_AGENT_STRUCTURED === '1') {
          emit(
            `@@PARTIAL_FAILED@@${JSON.stringify({
              failedPages: failedPageIds,
              errors,
            })}`,
          )
        }
        await finalize({
          action: 'finalize_config',
          name: options.name || '未命名原型',
          routes: collectedRoutes,
          pageOrder: approvedIds,
          dropPages: failedPageIds,
          planApproved: true,
        }).catch(() => {})
      }
      throw new Error(errors.join('；'))
    }

    const finalized = await finalize({
      action: 'finalize_config',
      name: options.name || '未命名原型',
      routes: collectedRoutes,
      pageOrder: approvedIds,
      planApproved: true,
    })
    if (!finalized.ok) {
      throw new Error(`汇总 config.js 失败：${finalized.error}`)
    }
    emit(
      `[stage] 全部 ${completedCount} 个页面已生成并汇总路由（${finalized.data?.viewer || ''}）`,
    )
  } finally {
    persistentBridge?.close()
  }
}
