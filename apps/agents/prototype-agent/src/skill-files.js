/**
 * 原型智能体只读技能与参考文件读取器：按智能体隔离目录，严禁越权或跨端读取。
 */

import fs from 'node:fs'
import path from 'node:path'
import { AGENT_DIR } from '../../shared/src/config.js'

export const PROTOTYPE_REFERENCES_DIR = path.join(
  AGENT_DIR,
  'prototype-agent',
  'references',
)
export const SHARED_SKILLS_DIR = path.join(AGENT_DIR, 'shared', 'skills')

const SKILL_TEXT_EXT = new Set(['.md', '.txt', '.json', '.js', '.html', '.css'])

function allowedSkillRoots(agentId = 'prototype-agent') {
  const aid = String(agentId || '').trim() || 'prototype-agent'
  const roots = [
    path.resolve(AGENT_DIR, aid, 'skills'),
    path.resolve(SHARED_SKILLS_DIR),
  ]
  if (aid === 'prototype-agent' || aid.startsWith('prototype-')) {
    roots.push(path.resolve(PROTOTYPE_REFERENCES_DIR))
  }
  return roots
}

function isInsideAllowedRoot(candidate, roots) {
  return roots.some(
    (root) => candidate === root || candidate.startsWith(root + path.sep),
  )
}

function relativeSkillLabel(absolute, roots) {
  for (const root of roots) {
    if (absolute.startsWith(root + path.sep)) {
      return path.relative(root, absolute).split(path.sep).join('/')
    }
  }
  return path.basename(absolute)
}

/**
 * 读取技能与参考文件：严格隔离在当前智能体（agentId）自身 skills/、
 * 全局 shared/skills/ 与（仅原型家族可用）prototype-agent/references/。
 */
export function readSkillFile(rawPath, options = {}) {
  const raw = String(rawPath || '').trim()
  if (!raw) return { ok: false, error: 'path 不能为空' }

  const agentId = String(options.agentId || '').trim() || 'prototype-agent'
  const roots = allowedSkillRoots(agentId)
  const ownSkillsDir = roots[0]
  const isProto =
    agentId === 'prototype-agent' || agentId.startsWith('prototype-')

  const candidates = []
  if (path.isAbsolute(raw)) {
    candidates.push(path.resolve(raw))
  } else {
    candidates.push(path.resolve(ownSkillsDir, raw))
    candidates.push(path.resolve(SHARED_SKILLS_DIR, raw))
    if (isProto) {
      const normalized = raw.replace(/^_shared\//, '')
      candidates.push(path.resolve(PROTOTYPE_REFERENCES_DIR, normalized))
      candidates.push(path.resolve(PROTOTYPE_REFERENCES_DIR, raw))
    }
  }

  const allowed = candidates.filter((c) => isInsideAllowedRoot(c, roots))
  if (!allowed.length) {
    return {
      ok: false,
      error: `只能读取当前智能体（${agentId}）所属技能、共用技能或参考目录下的文件：${raw}`,
    }
  }

  const absolute = allowed.find((p) => fs.existsSync(p)) || allowed[0]
  if (!SKILL_TEXT_EXT.has(path.extname(absolute).toLowerCase())) {
    return {
      ok: false,
      error: `只支持文本技能文件（${[...SKILL_TEXT_EXT].join(' ')}）`,
    }
  }
  if (!fs.existsSync(absolute)) {
    return { ok: false, error: `文件不存在：${raw}` }
  }

  const stat = fs.statSync(absolute)
  if (!stat.isFile()) return { ok: false, error: `不是文件：${raw}` }
  if (stat.size > 256 * 1024)
    return { ok: false, error: '文件过大，请读取具体段落' }

  return {
    ok: true,
    text: fs.readFileSync(absolute, 'utf8'),
    path: absolute,
    skillPath: relativeSkillLabel(absolute, roots),
  }
}
