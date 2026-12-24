/**
 * 统一读取 AI_CONFIG_DIR/skills-state.json 与各智能体 skills 下已启用的自定义规范文档，
 * 确保用户在「智能体中心」启用/停用或新建 Skill 规范后，对应智能体真正生效。
 *
 * 状态文件按智能体分桶：{ "<智能体 id>": { "<技能 id>": true | false } }，
 * 共用技能放在 shared 桶；旧版「技能 → 开关」整体按 shared 处理。
 */
import fs from 'node:fs'
import path from 'node:path'
import { AGENT_DIR } from './config.js'
import { getInt } from './guard-rules.js'

/** 共用技能（shared/skills）在状态文件里的归属键。 */
export const SHARED_AGENT_ID = 'shared'

export const LEGACY_SKILL_IDS = new Map([
  ['gov-admin', 'ui-admin'],
  ['gov-mobile', 'ui-mobile'],
  ['gov-screen', 'ui-screen'],
])

const LEGACY_SKILL_ID_BY_CANONICAL = new Map(
  [...LEGACY_SKILL_IDS].map(([legacy, canonical]) => [canonical, legacy]),
)

/** 原型绘制端共享技术参考目录（不属于任何智能体可控 Skill，只随画页会话自动加载）。 */
export const PROTOTYPE_REFERENCES_DIR = path.join(
  AGENT_DIR,
  'prototype-agent',
  'references',
)

const PAGE_WRITER_AGENT_IDS = new Set([
  'prototype-mobile-agent',
  'prototype-admin-agent',
  'prototype-screen-agent',
])

/** 把旧技能 id 解析为当前规范名；未知 id 原样返回。 */
export function canonicalSkillId(skillId) {
  return LEGACY_SKILL_IDS.get(skillId) ?? skillId
}

/** 规范成「智能体 → 技能 → 开关」；旧版扁平格式整体归到 shared，shared 桶自己的值优先。 */
function normalizeSkillsState(raw) {
  const state = {}
  if (!raw || typeof raw !== 'object') return state
  const legacy = {}
  for (const [key, value] of Object.entries(raw)) {
    if (value && typeof value === 'object') state[key] = value
    else legacy[key] = Boolean(value)
  }
  if (Object.keys(legacy).length) {
    state[SHARED_AGENT_ID] = { ...legacy, ...state[SHARED_AGENT_ID] }
  }
  return state
}

export function loadSkillsState(aiConfigDir) {
  if (!aiConfigDir) return {}
  const statePath = path.join(aiConfigDir, 'skills-state.json')
  if (!fs.existsSync(statePath)) return {}
  try {
    return normalizeSkillsState(JSON.parse(fs.readFileSync(statePath, 'utf8')))
  } catch {
    return {}
  }
}

/**
 * 某技能对某智能体是否启用：智能体自己的开关优先，没设过才沿用 shared 里的
 * 全局开关（旧版迁移过来的），都没设过默认启用。
 */
export function isSkillEnabled(skillId, state, agentId = SHARED_AGENT_ID) {
  if (!skillId) return true
  const canonical = canonicalSkillId(skillId)
  const legacy = LEGACY_SKILL_ID_BY_CANONICAL.get(canonical)
  for (const id of new Set([agentId, SHARED_AGENT_ID])) {
    const switches = state?.[id]
    if (!switches || typeof switches !== 'object') continue
    // 新配置优先；只有新 key 不存在时才回退到旧 gov-* 开关。
    if (Object.hasOwn(switches, canonical)) return Boolean(switches[canonical])
    if (legacy && Object.hasOwn(switches, legacy)) {
      return Boolean(switches[legacy])
    }
  }
  return true
}

/** 递归收集某个 Skill 目录下的全部 .md 文件（优先排 SKILL.md，其后按相对路径有序排列）。 */
export function collectSkillMarkdownFiles(skillDir) {
  const files = []
  const walk = (dir, prefix) => {
    let entries
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true })
    } catch {
      return
    }
    entries.sort((a, b) => a.name.localeCompare(b.name))
    for (const entry of entries) {
      if (entry.name.startsWith('.')) continue
      const rel = prefix ? `${prefix}/${entry.name}` : entry.name
      const full = path.join(dir, entry.name)
      if (entry.isDirectory()) {
        walk(full, rel)
      } else if (entry.isFile() && entry.name.endsWith('.md')) {
        files.push(rel)
      }
    }
  }
  walk(skillDir, '')
  return files.sort((a, b) => {
    const aSkill = a === 'SKILL.md' || a.endsWith('/SKILL.md') ? 0 : 1
    const bSkill = b === 'SKILL.md' || b.endsWith('/SKILL.md') ? 0 : 1
    return aSkill - bSkill || a.localeCompare(b)
  })
}

/**
 * 收集某智能体当前实际启用的全部 Skill 条目（只扫自身 skills 与全局 shared/skills），
 * 绝不跨读其他智能体目录；新增即自动发现，删除即自动消失。
 */
export function collectActiveSkillEntries(
  agentId,
  aiConfigDir,
  agentsDir = AGENT_DIR,
  options = {},
) {
  const includeShared = options.includeShared !== false
  const excludeIds =
    options.excludeIds instanceof Set
      ? options.excludeIds
      : new Set(options.excludeIds || [])
  const state = loadSkillsState(aiConfigDir)
  const ownerIds = includeShared
    ? [...new Set([agentId, SHARED_AGENT_ID])]
    : [agentId]
  const found = []
  const seenKeys = new Set()

  for (const ownerId of ownerIds) {
    if (!ownerId) continue
    const skillsDir = path.join(agentsDir, ownerId, 'skills')
    if (!fs.existsSync(skillsDir)) continue
    const entries = fs
      .readdirSync(skillsDir, { withFileTypes: true })
      .filter((d) => d.isDirectory() && !d.name.startsWith('.'))
      .sort((a, b) => a.name.localeCompare(b.name))
    for (const entry of entries) {
      const skillId = entry.name
      if (excludeIds.has(skillId)) continue
      if (!isSkillEnabled(skillId, state, agentId)) continue
      const dirPath = path.join(skillsDir, skillId)
      const files = collectSkillMarkdownFiles(dirPath)
      if (files.length === 0) continue
      const key = `${ownerId}/${skillId}`
      if (seenKeys.has(key)) continue
      seenKeys.add(key)
      found.push({ ownerId, skillId, key, dirPath, files })
    }
  }
  return found
}

/**
 * 列出某智能体当前实际启用的 Skill 标识清单（`<owner>/<skillId>`），用于运行追踪与可观测核验。
 */
export function listActiveCustomSkills(
  agentId,
  aiConfigDir,
  agentsDir = AGENT_DIR,
  options = {},
) {
  return collectActiveSkillEntries(
    agentId,
    aiConfigDir,
    agentsDir,
    options,
  ).map((entry) => entry.key)
}

function readSkillBody(
  filePath,
  { stripFrontmatter = false, truncate = true } = {},
) {
  let content = fs.readFileSync(filePath, 'utf8').trim()
  if (stripFrontmatter) {
    content = content.replace(/^---[\s\S]*?---\s*/, '').trim()
  }
  if (!content) return ''
  if (!truncate) return content
  const limit = getInt('skills.injectMaxChars')
  return content.length > limit
    ? `${content.slice(0, limit)}\n（已截断，完整规范见文件）`
    : content
}

/**
 * 读取原型绘制端共用的底层工程参考（项目契约与 Lucide/Picsum 用法），
 * 存放于 prototype-agent/references/，不进入任何智能体的 Skill 开关列表。
 */
export function readPrototypeEngineReferences(
  referencesDir = PROTOTYPE_REFERENCES_DIR,
) {
  const relFiles = [
    'ui-media/v1/SKILL.md',
    'ui-media/v1/references/lucide-icons.md',
    'ui-media/v1/references/picsum-usage.md',
    'project-rules.md',
  ]
  const parts = []
  for (const rel of relFiles) {
    const full = path.join(referencesDir, rel)
    if (!fs.existsSync(full)) continue
    let raw = readSkillBody(full, { stripFrontmatter: true, truncate: false })
    if (rel === 'project-rules.md') {
      raw = raw
        .replace(/## 1\. 产物目录结构[\s\S]*?(?=## 3\. 共享主题)/, '')
        .trim()
    }
    if (raw) {
      parts.push(`### ${rel}\n${raw}`)
    }
  }
  return parts.join('\n\n')
}

/**
 * 收集某智能体自身名下及全局 shared 的已启用 Skill（支持任意多层 .md 子目录），
 * 拼成附录块注入系统提示词；其他专职智能体目录绝不串入。
 */
export function buildActiveSkillContext(
  agentId,
  aiConfigDir,
  agentsDir = AGENT_DIR,
  options = {},
) {
  const entries = collectActiveSkillEntries(
    agentId,
    aiConfigDir,
    agentsDir,
    options,
  )
  const sections = []
  for (const entry of entries) {
    for (const relFile of entry.files) {
      const body = readSkillBody(path.join(entry.dirPath, relFile), {
        stripFrontmatter: Boolean(options.stripFrontmatter),
        truncate: options.truncate !== false,
      })
      if (!body) continue
      sections.push(`### Skill: ${entry.skillId}/${relFile}\n${body}`)
    }
  }
  if (!sections.length) return ''
  return `\n\n## 当前已加载的额外规范（来自智能体中心 Skills）\n\n${sections.join('\n\n')}`
}

/**
 * 为原型单页生成/修订即时读取目标端智能体自己的全部已启用 Skill + 工程基础参考，
 * 无缓存实时感知配置开关与磁盘增删，绝不跨读其他端。
 */
export function readAgentSkillDigest(agentId, options = {}) {
  const aiConfigDir = options.aiConfigDir
  const agentsDir = options.agentsDir || AGENT_DIR
  const referencesDir = options.referencesDir || PROTOTYPE_REFERENCES_DIR
  const entries = collectActiveSkillEntries(agentId, aiConfigDir, agentsDir, {
    includeShared: options.includeShared !== false,
    excludeIds: options.excludeIds,
  })
  const parts = []
  for (const entry of entries) {
    for (const relFile of entry.files) {
      const body = readSkillBody(path.join(entry.dirPath, relFile), {
        stripFrontmatter: true,
        truncate: false,
      })
      if (body) parts.push(`### ${entry.skillId}/${relFile}\n${body}`)
    }
  }
  if (
    options.includeEngineRefs !== false &&
    PAGE_WRITER_AGENT_IDS.has(agentId)
  ) {
    const engineRefs = readPrototypeEngineReferences(referencesDir)
    if (engineRefs) parts.push(engineRefs)
  }
  return parts.join('\n\n')
}
