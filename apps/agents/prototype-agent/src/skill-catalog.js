/**
 * 原型智能体各自物理技能目录的发现与路径解析（每个智能体只读自己目录，绝不跨读）。
 */

import fs from 'node:fs'
import path from 'node:path'
import { AGENT_DIR } from '../../shared/src/config.js'
import { canonicalSkillId } from '../../shared/src/skills-loader.js'

const PROTOTYPE_AGENT_IDS = [
  'prototype-agent',
  'prototype-mobile-agent',
  'prototype-admin-agent',
  'prototype-screen-agent',
]

/** 某原型智能体专属 skill 目录：apps/agents/<agentId>/skills */
export function agentSkillsDir(
  agentId = 'prototype-agent',
  agentsDir = AGENT_DIR,
) {
  return path.join(agentsDir, agentId, 'skills')
}

function compareVersion(a, b) {
  const pa = String(a)
    .split(/[.-]/)
    .map((n) => Number.parseInt(n, 10) || 0)
  const pb = String(b)
    .split(/[.-]/)
    .map((n) => Number.parseInt(n, 10) || 0)
  for (let i = 0; i < Math.max(pa.length, pb.length); i += 1) {
    const d = (pa[i] || 0) - (pb[i] || 0)
    if (d !== 0) return d
  }
  return String(a).localeCompare(String(b))
}

export function listSkills(agentId = '', agentsDir = AGENT_DIR) {
  const found = []
  const targets = agentId ? [agentId] : PROTOTYPE_AGENT_IDS
  for (const owner of targets) {
    const dirRoot = agentSkillsDir(owner, agentsDir)
    if (!fs.existsSync(dirRoot)) continue
    for (const kind of fs.readdirSync(dirRoot).sort()) {
      const kindDir = path.join(dirRoot, kind)
      if (kind.startsWith('.') || kind.startsWith('_')) continue
      if (!fs.statSync(kindDir).isDirectory()) continue
      if (fs.existsSync(path.join(kindDir, 'SKILL.md'))) {
        found.push({
          agentId: owner,
          kind,
          version: 'default',
          name: `${kind}-default`,
          dir: kindDir,
        })
      }
      for (const version of fs.readdirSync(kindDir).sort()) {
        const dir = path.join(kindDir, version)
        if (!fs.statSync(dir).isDirectory()) continue
        const entry = path.join(dir, 'SKILL.md')
        if (fs.existsSync(entry)) {
          found.push({
            agentId: owner,
            kind,
            version,
            name: `${kind}-${version}`,
            dir,
          })
        }
      }
    }
  }
  return found
}

export function resolveSkillDirs({
  agentId = '',
  kind,
  version,
  agentsDir = AGENT_DIR,
} = {}) {
  const all = listSkills(agentId, agentsDir)
  if (!all.length) return []
  const kinds = String(kind || '')
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
  if (!kinds.length) return all.map((s) => s.dir)

  const dirs = []
  for (const requested of kinds) {
    const k = canonicalSkillId(requested)
    const ofKind = all.filter((s) => s.kind === k)
    if (!ofKind.length) {
      throw new Error(
        `没有名为 ${k} 的原型技能；可用：${[...new Set(all.map((s) => s.kind))].join(', ')}`,
      )
    }
    if (version) {
      const exact = ofKind.find((s) => s.version === version)
      if (!exact) {
        throw new Error(
          `${k} 没有版本 ${version}；可用：${ofKind.map((s) => s.version).join(', ')}`,
        )
      }
      if (!dirs.includes(exact.dir)) dirs.push(exact.dir)
    } else {
      const latest = ofKind.sort((a, b) =>
        compareVersion(b.version, a.version),
      )[0]
      if (!dirs.includes(latest.dir)) dirs.push(latest.dir)
    }
  }
  return dirs
}
