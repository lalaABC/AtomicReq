/**
 * 契约测试：
 * - 技能按智能体隔离——某智能体名下的技能只进它自己的系统提示词；
 * - 原型技能从 gov-* 重命名为 ui-* 后，旧持久化开关仍然生效，
 *   且新旧配置并存时以 ui-* 为准，不能把已停用的技能静默重新启用。
 */

import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  listSkills,
  resolveSkillDirs,
} from '../../prototype-agent/src/session.js'
import { createBridgeTools } from '../../prototype-agent/src/tools.js'
import {
  buildActiveSkillContext,
  canonicalSkillId,
  isSkillEnabled,
  listActiveCustomSkills,
  loadSkillsState,
  readAgentSkillDigest,
} from '../src/skills-loader.js'

const AGENT_DIR = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  '..',
  '..',
  'prototype-agent',
)

const RENAMES = [
  ['gov-admin', 'ui-admin'],
  ['gov-mobile', 'ui-mobile'],
  ['gov-screen', 'ui-screen'],
]

/** 在临时智能体包里写一个技能：<agentsDir>/<agentId>/skills/<skillId>/<filename> */
function writeSkill(agentsDir, agentId, skillId, filename, content) {
  const filePath = path.join(agentsDir, agentId, 'skills', skillId, filename)
  fs.mkdirSync(path.dirname(filePath), { recursive: true })
  fs.writeFileSync(filePath, content, 'utf8')
}

function writeState(configDir, state) {
  fs.mkdirSync(configDir, { recursive: true })
  fs.writeFileSync(
    path.join(configDir, 'skills-state.json'),
    JSON.stringify(state),
    'utf8',
  )
}

test('某智能体名下的技能只进自己的系统提示词，不进其他智能体', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'skills-isolation-'))
  const agentsDir = path.join(root, 'agents')
  const configDir = path.join(root, 'ai')
  try {
    writeSkill(
      agentsDir,
      'requirement-agent',
      'clarify',
      'SKILL.md',
      '# 澄清规范\n',
    )
    writeSkill(
      agentsDir,
      'growth-agent',
      'sanitize',
      'SKILL.md',
      '# 脱敏规范\n',
    )
    writeSkill(
      agentsDir,
      'shared',
      '_shared',
      'project-rules.md',
      '# 项目共享规范\n',
    )
    writeState(configDir, {
      'requirement-agent': { clarify: true },
      'growth-agent': { sanitize: true },
      shared: { _shared: true },
    })

    const requirement = buildActiveSkillContext(
      'requirement-agent',
      configDir,
      agentsDir,
    )
    assert.ok(requirement.includes('Skill: clarify/SKILL.md'), requirement)
    assert.ok(
      requirement.includes('Skill: _shared/project-rules.md'),
      '共用技能对每个智能体都可见',
    )
    assert.ok(
      !requirement.includes('Skill: sanitize/'),
      `成长智能体的技能不得进需求智能体：${requirement}`,
    )

    const growth = buildActiveSkillContext('growth-agent', configDir, agentsDir)
    assert.ok(growth.includes('Skill: sanitize/SKILL.md'), growth)
    assert.ok(growth.includes('Skill: _shared/project-rules.md'), growth)
    assert.ok(
      !growth.includes('Skill: clarify/'),
      `需求智能体的技能不得进成长智能体：${growth}`,
    )

    // 停用自己名下的技能只影响自己，共用技能不受影响。
    writeState(configDir, {
      'requirement-agent': { clarify: false },
      'growth-agent': { sanitize: true },
      shared: { _shared: true },
    })
    const toggled = buildActiveSkillContext(
      'requirement-agent',
      configDir,
      agentsDir,
    )
    assert.ok(!toggled.includes('Skill: clarify/'), toggled)
    assert.ok(toggled.includes('Skill: _shared/project-rules.md'), toggled)
  } finally {
    fs.rmSync(root, { recursive: true, force: true })
  }
})

test('旧版「技能 → 开关」按 shared 处理，全局停用对各智能体仍然生效', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'skills-legacy-'))
  const agentsDir = path.join(root, 'agents')
  const configDir = path.join(root, 'ai')
  try {
    writeSkill(
      agentsDir,
      'requirement-agent',
      'sql-standards',
      'SKILL.md',
      '# SQL 规范\n',
    )
    writeSkill(
      agentsDir,
      'growth-agent',
      'sql-standards',
      'SKILL.md',
      '# SQL 规范\n',
    )
    writeSkill(
      agentsDir,
      'shared',
      '_shared',
      'project-rules.md',
      '# 项目共享规范\n',
    )
    writeState(configDir, { 'sql-standards': false, _shared: true })

    assert.deepEqual(loadSkillsState(configDir), {
      shared: { 'sql-standards': false, _shared: true },
    })
    for (const agentId of ['requirement-agent', 'growth-agent']) {
      const context = buildActiveSkillContext(agentId, configDir, agentsDir)
      assert.ok(
        !context.includes('Skill: sql-standards/'),
        `旧全局停用开关对 ${agentId} 必须继续生效：${context}`,
      )
      assert.ok(context.includes('Skill: _shared/project-rules.md'), context)
    }

    // 智能体自己设过开关后，以自己的为准。
    writeState(configDir, {
      'requirement-agent': { 'sql-standards': true },
      shared: { 'sql-standards': false, _shared: true },
    })
    assert.ok(
      buildActiveSkillContext(
        'requirement-agent',
        configDir,
        agentsDir,
      ).includes('Skill: sql-standards/SKILL.md'),
    )
    assert.ok(
      !buildActiveSkillContext('growth-agent', configDir, agentsDir).includes(
        'Skill: sql-standards/',
      ),
    )
  } finally {
    fs.rmSync(root, { recursive: true, force: true })
  }
})

test('旧 gov-* 停用开关映射到 ui-*，不会静默重新启用', () => {
  for (const [legacy, canonical] of RENAMES) {
    assert.equal(canonicalSkillId(legacy), canonical)
    assert.equal(
      isSkillEnabled(canonical, { shared: { [legacy]: false } }),
      false,
    )
    assert.equal(isSkillEnabled(legacy, { shared: { [legacy]: false } }), false)
  }
  assert.equal(isSkillEnabled('ui-admin', {}), true, '没有配置时技能默认启用')
})

test('新 ui-* 配置优先于旧 gov-* 配置', () => {
  assert.equal(
    isSkillEnabled('ui-admin', {
      shared: { 'gov-admin': false, 'ui-admin': true },
    }),
    true,
  )
  assert.equal(
    isSkillEnabled('ui-admin', {
      shared: { 'gov-admin': true, 'ui-admin': false },
    }),
    false,
  )
})

test('自定义技能 id 按原样解析，不会命中原型链属性', () => {
  for (const skillId of [
    'ui-content-rules',
    'gov-content-rules',
    'constructor',
    'toString',
  ]) {
    assert.equal(canonicalSkillId(skillId), skillId)
  }
  assert.equal(isSkillEnabled('constructor', {}), true)
  assert.equal(
    isSkillEnabled(
      'constructor',
      JSON.parse('{"shared":{"constructor":false}}'),
    ),
    false,
  )
})

test('任意智能体目录新增嵌套 Skill 即自动读取，删除即自动消失，且各智能体物理隔离', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'skills-context-'))
  const agentsDir = path.join(root, 'agents')
  const configDir = path.join(root, 'ai')
  try {
    writeSkill(
      agentsDir,
      'prototype-mobile-agent',
      'mobile-brand',
      'v1/SKILL.md',
      '# 移动端品牌规范\n仅移动端生效',
    )
    writeSkill(
      agentsDir,
      'prototype-mobile-agent',
      'mobile-brand',
      'v1/references/tokens.md',
      '## 色板明细\n主色 #1677ff',
    )
    writeSkill(
      agentsDir,
      'prototype-admin-agent',
      'admin-only',
      'SKILL.md',
      '# 管理端专属规范',
    )

    const mobileCtx = buildActiveSkillContext(
      'prototype-mobile-agent',
      configDir,
      agentsDir,
    )
    assert.ok(mobileCtx.includes('Skill: mobile-brand/v1/SKILL.md'))
    assert.ok(mobileCtx.includes('Skill: mobile-brand/v1/references/tokens.md'))
    assert.ok(!mobileCtx.includes('admin-only'))

    // 停用仅影响所属智能体
    writeState(configDir, {
      'prototype-mobile-agent': { 'mobile-brand': false },
    })
    assert.equal(
      buildActiveSkillContext('prototype-mobile-agent', configDir, agentsDir),
      '',
    )
    assert.ok(
      buildActiveSkillContext(
        'prototype-admin-agent',
        configDir,
        agentsDir,
      ).includes('Skill: admin-only/SKILL.md'),
    )

    // 重新启用后删除目录 -> 自动消失
    writeState(configDir, {})
    assert.ok(
      listActiveCustomSkills(
        'prototype-mobile-agent',
        configDir,
        agentsDir,
      ).includes('prototype-mobile-agent/mobile-brand'),
    )
    fs.rmSync(
      path.join(agentsDir, 'prototype-mobile-agent', 'skills', 'mobile-brand'),
      { recursive: true, force: true },
    )
    assert.equal(
      listActiveCustomSkills('prototype-mobile-agent', configDir, agentsDir)
        .length,
      0,
    )
  } finally {
    fs.rmSync(root, { recursive: true, force: true })
  }
})

test('三端原型视觉 Skill 物理归属到各专职端智能体，不再全堆在 prototype-agent', () => {
  const skills = listSkills()
  assert.deepEqual(skills.map((s) => `${s.agentId}:${s.kind}`).sort(), [
    'prototype-admin-agent:ui-admin',
    'prototype-mobile-agent:ui-mobile',
    'prototype-screen-agent:ui-screen',
  ])
  for (const [legacy] of RENAMES) {
    assert.ok(
      !skills.some((s) => s.kind === legacy),
      `旧目录 ${legacy} 不应再被当作技能加载`,
    )
  }
  assert.deepEqual(
    resolveSkillDirs({
      agentId: 'prototype-mobile-agent',
      kind: 'gov-mobile',
    }).map((dir) => path.basename(path.dirname(dir))),
    ['ui-mobile'],
  )
  assert.deepEqual(resolveSkillDirs({ agentId: 'prototype-agent' }), [])

  for (const skill of skills) {
    const content = fs.readFileSync(path.join(skill.dir, 'SKILL.md'), 'utf8')
    assert.ok(!content.includes('政务'), `${skill.kind} 仍含政务专用描述`)
    assert.ok(!content.includes('prototype-gov-'))
    assert.ok(content.includes(`name: prototype-${skill.kind}`))
  }

  // 原型端运行时读取严格隔离：移动端绝不读后台与大屏 Skill
  const emptyConfig = fs.mkdtempSync(
    path.join(os.tmpdir(), 'skills-proto-iso-'),
  )
  try {
    const mobileDigest = readAgentSkillDigest('prototype-mobile-agent', {
      aiConfigDir: emptyConfig,
    })
    assert.ok(mobileDigest.includes('ui-mobile/v1/SKILL.md'))
    assert.ok(!mobileDigest.includes('ui-admin/v1/SKILL.md'))
    assert.ok(!mobileDigest.includes('ui-screen/v1/SKILL.md'))
    assert.ok(mobileDigest.includes('project-rules.md'))
    assert.ok(mobileDigest.includes('ui-media/v1/SKILL.md'))

    assert.equal(
      readAgentSkillDigest('prototype-agent', { aiConfigDir: emptyConfig }),
      '',
    )
  } finally {
    fs.rmSync(emptyConfig, { recursive: true, force: true })
  }
})

test('可执行工具与 CLI 只把 admin/mobile/screen 展示为可审批业务端', () => {
  const help = execFileSync(
    process.execPath,
    [path.join(AGENT_DIR, 'src', 'cli.js'), '--help'],
    {
      encoding: 'utf8',
    },
  )
  assert.match(help, /--endpoints[^\n]*admin,mobile,screen/)
  assert.ok(
    !/--endpoints[^\n]*kiosk/.test(help),
    '--endpoints 不得把 kiosk 列为可审批端',
  )
  assert.ok(!help.includes('ui-kiosk'), '废弃的 ui-kiosk 不应再留在帮助文案里')
  assert.match(help, /client 仅作旧输入别名/)

  const bridgeTools = createBridgeTools({
    bridge: async () => ({ ok: true, data: {} }),
  })
  const listTool = bridgeTools.find((tool) => tool.name === 'list_projects')
  assert.ok(listTool, '应存在 list_projects 工具')
  assert.ok(
    !listTool.description.includes('不确定输出路径'),
    'list_projects 不得再提示模型自行选择输出路径',
  )
  assert.match(listTool.description, /只列出本项目下的原型/)

  const reviseRegionTool = bridgeTools.find(
    (tool) => tool.name === 'revise_region',
  )
  assert.ok(reviseRegionTool, '应存在 revise_region 局部区块修订工具')

  const detectTool = bridgeTools.find(
    (tool) => tool.name === 'detect_endpoints',
  )
  assert.ok(detectTool, '应存在 detect_endpoints 工具')
  assert.match(detectTool.description, /admin\/mobile\/screen/)
  assert.ok(
    !detectTool.description.includes('自助终端'),
    'kiosk 不得出现在业务端识别描述里',
  )
})

test('内置需求澄清与闭环补齐 Skill 可被 skills-loader 正确发现并按智能体隔离注入', () => {
  const emptyConfig = fs.mkdtempSync(path.join(os.tmpdir(), 'skills-builtin-'))
  try {
    const reqSkills = listActiveCustomSkills('requirement-agent', emptyConfig)
    assert.ok(
      reqSkills.includes('requirement-agent/requirement-clarification'),
      `应发现 requirement-clarification：${reqSkills}`,
    )
    assert.ok(
      !reqSkills.includes('closure-review-agent/closure-gap-remediation'),
      '不得串入闭环审核技能',
    )

    const reviewSkills = listActiveCustomSkills(
      'closure-review-agent',
      emptyConfig,
    )
    assert.ok(
      reviewSkills.includes('closure-review-agent/closure-gap-remediation'),
      `应发现 closure-gap-remediation：${reviewSkills}`,
    )
    assert.ok(
      !reviewSkills.includes('requirement-agent/requirement-clarification'),
      '不得串入需求澄清技能',
    )

    const reqContext = buildActiveSkillContext('requirement-agent', emptyConfig)
    assert.match(reqContext, /Skill: requirement-clarification\/SKILL\.md/)
    assert.match(reqContext, /name: requirement-clarification/)
    assert.match(reqContext, /phase: "clarify"/)
    assert.match(reqContext, /phase: "assemble"/)
    assert.doesNotMatch(reqContext, /closure-gap-remediation/)

    const reviewContext = buildActiveSkillContext(
      'closure-review-agent',
      emptyConfig,
    )
    assert.match(reviewContext, /Skill: closure-gap-remediation\/SKILL\.md/)
    assert.match(reviewContext, /name: closure-gap-remediation/)
    assert.match(reviewContext, /suggested_answers/)
    assert.doesNotMatch(reviewContext, /requirement-clarification/)
  } finally {
    fs.rmSync(emptyConfig, { recursive: true, force: true })
  }
})
