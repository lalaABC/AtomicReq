#!/usr/bin/env node
/**
 * 原型生成 agent 的命令行入口（高保真 HTML 直接输出架构）。
 *
 * 模式：
 *   --plan                  规划模式（只读，输出三端识别与页面清单）
 *   --approve-plan --pages  正式生成模式（主题先行 + 有限并发逐页生成）
 *   --approve-plan --revise 单页局部修订模式（先 read_page 再 revise_page）
 *
 * 退出码：0 成功；1 生成失败；2 参数或环境问题。
 */

import fs from 'node:fs'
import path from 'node:path'
import {
  AI_CONFIG_DIR,
  API_ROOT,
  agentModelRef,
  applyProjectConfig,
  checkProjectConfig,
  configuredModelExists,
  loadEnvFiles,
} from '../../shared/src/config.js'

loadEnvFiles()
applyProjectConfig()

const { createPrototypeSession, attachConsoleTrace, runFailure, listSkills } =
  await import('./session.js')
const { createBridgeTools, callBridge } = await import('./tools.js')
const {
  buildMemoryGuardSection,
  readProjectMemories,
  runConcurrentGeneration,
  skillForPageId,
} = await import('./orchestrator.js')

const USAGE = `用法：
  node apps/agents/prototype-agent/src/cli.js [选项] "需求描述"

选项：
  --spec <pdf>         先解析规格 PDF，再按其页面生成
  --name <名称>        项目名称
  --model <模型>       指定模型，如 provider/model
  --thinking <级别>    off | minimal | low | medium | high
  --python <路径>      Python 解释器，默认 python3
  --skill <类型>       （仅打印/兼容选项）指定原型端技能标识，如 ui-admin,ui-mobile
  --skill-version <v>  锁定技能版本，如 v1
  --list-skills        列出各原型智能体自有技能后退出
  --plan               只产出方案（含三端业务端识别），不写文件
  --approve-plan       用户已确认方案，允许真正落盘
  --endpoints <列表>   已确认业务端（admin,mobile,screen），逗号分隔；client 仅作旧输入别名
  --pages <列表>       已确认页面 id，逗号分隔
  --locked <列表>      已加人工精修锁的页面 id，逗号分隔
  --concurrency <n>    并发逐页生成路数（默认 5，上限 6）
  --revise <pageId>    单页局部修订模式，读取该页 HTML 并按意见修改
  --selector <css>     配合 --revise 使用，指定选中的 data-region 或选择器
  --dry-run            预演模式，不写文件
  --quiet              只输出最终结果
  -h, --help           显示帮助

落盘目录不在命令行里传：由服务端注入的 PROTOTYPE_ID / PROTOTYPE_TENANT_ID /
PROTOTYPE_PROJECT_ID（生成期另有 PROTOTYPE_RUN_ID）推导，缺失即报错退出。`

const VALUE_FLAGS = new Set([
  '--agent',
  '--spec',
  '--name',
  '--model',
  '--thinking',
  '--python',
  '--skill',
  '--skill-version',
  '--endpoints',
  '--pages',
  '--locked',
  '--concurrency',
  '--revise',
  '--selector',
])

function splitCsv(raw) {
  return String(raw || '')
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
}

function parseArgs(argv) {
  const options = { prompt: '', dryRun: false, quiet: false }
  const rest = []
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i]
    if (arg === '-h' || arg === '--help') {
      options.help = true
    } else if (arg === '--dry-run') {
      options.dryRun = true
    } else if (arg === '--plan') {
      options.plan = true
    } else if (arg === '--approve-plan') {
      options.approvePlan = true
    } else if (arg === '--quiet') {
      options.quiet = true
    } else if (arg === '--list-skills') {
      options.listSkills = true
    } else if (VALUE_FLAGS.has(arg)) {
      const value = argv[i + 1]
      if (value === undefined) throw new Error(`${arg} 缺少参数值`)
      options[arg.slice(2).replace(/-([a-z])/g, (_m, ch) => ch.toUpperCase())] =
        value
      i += 1
    } else if (arg.startsWith('--')) {
      throw new Error(`未知选项：${arg}`)
    } else {
      rest.push(arg)
    }
  }
  options.prompt = rest.join(' ').trim()
  options.approvedEndpoints = splitCsv(options.endpoints)
  options.approvedPages = splitCsv(options.pages)
  options.lockedPages = splitCsv(options.locked)
  return options
}

function targetRegionFromSelector(selector) {
  const match = String(selector || '').match(
    /\[data-region\s*=\s*["']?([A-Za-z0-9_-]+)["']?\]/i,
  )
  return match ? match[1] : ''
}

function buildUserMessage(options) {
  const lines = []
  if (options.revise) {
    const targetRegion = targetRegionFromSelector(options.selector)
    lines.push(`运行模式：单页修订`)
    lines.push(
      `目标页面：${options.revise}（端技能：${skillForPageId(options.revise)}）`,
    )
    if (options.selector) {
      lines.push(`目标区域选择器：${options.selector}`)
    }
    if (targetRegion) {
      lines.push(`目标 data-region：${targetRegion}`)
    }
    if (options.prompt) lines.push(`修改要求：${options.prompt}`)
    return lines.join('\n')
  }
  if (options.spec) {
    lines.push(`规格文件路径：${path.resolve(options.spec)}`)
  }
  if (options.name) lines.push(`项目名称：${options.name}`)
  if (options.pages) {
    lines.push(`已确认页面清单：${options.pages}`)
  }
  if (options.prompt) lines.push(`需求：${options.prompt}`)
  if (options.plan) {
    lines.push('运行模式：只读规划（plan_only）')
  } else if (options.dryRun) {
    lines.push('运行模式：只读预演（dry_run）')
  } else if (!options.approvePlan) {
    lines.push('审批状态：待确认（未获批前禁止写入）')
  }
  if (lines.length === 0) throw new Error('缺少需求描述')
  return lines.join('\n')
}

function requireRunInjection() {
  const missing = [
    'PROTOTYPE_TENANT_ID',
    'PROTOTYPE_PROJECT_ID',
    'PROTOTYPE_ID',
  ].filter((name) => !process.env[name])
  if (missing.length) {
    throw new Error(
      `缺少服务端注入的本次运行原型：${missing.join('、')}（落盘目录无从推导，拒绝启动）`,
    )
  }
}

async function preflight(pythonPath) {
  requireRunInjection()
  const config = checkProjectConfig()
  if (!config.ok) {
    throw new Error(
      `缺少全局 AI 配置（${AI_CONFIG_DIR}）：\n  ${config.missing.join('\n  ')}\n` +
        '启动一次 API 会自动从 examples 播种。',
    )
  }
  if (
    !fs.existsSync(path.join(API_ROOT, 'app', 'prototype', 'agent_bridge.py'))
  ) {
    throw new Error(
      `未找到 app/prototype/agent_bridge.py（API_ROOT=${API_ROOT}）`,
    )
  }
  const probe = await callBridge(
    { action: 'plan_check', pages: [] },
    { pythonPath },
  )
  if (!probe.ok && /无法启动 Python 桥接/.test(probe.error || '')) {
    throw new Error(`${probe.error}\n请确认已在仓库根安装依赖（uv sync）。`)
  }
}

async function runSingleSession(options, userMessage) {
  const allowWrite = !options.dryRun && !options.plan
  const planApproved = options.approvePlan === true && !options.plan
  const targetRegion = targetRegionFromSelector(options.selector)
  const onlyTools = options.revise
    ? ['read', 'read_page', 'revise_page', 'revise_region', 'inspect_project']
    : options.plan
      ? [
          'read',
          'detect_endpoints',
          'plan_check',
          'inspect_project',
          'read_project_memories',
          'list_projects',
          'parse_spec',
        ]
      : undefined
  const agentId = options.agent || 'prototype-agent'

  const tools = createBridgeTools({
    pythonPath: options.python,
    agentId,
    allowWrite,
    planApproved,
    approvedEndpoints: options.approvedEndpoints,
    approvedPages: options.approvedPages,
    lockedPages: options.lockedPages,
    targetRegion,
    onlyTools,
  })
  const session = await createPrototypeSession({
    tools,
    agentId,
    model: options.model,
    thinkingLevel: options.thinking,
  })

  if (!options.quiet) attachConsoleTrace(session)

  // 规划模式自动注入项目范围红线与既定决策，避免模型漏调 read_project_memories
  let finalMessage = userMessage
  if (options.plan) {
    const memoryCatalog = await readProjectMemories(options)
    const memoryGuard = buildMemoryGuardSection(memoryCatalog)
    if (memoryGuard) {
      finalMessage = `${memoryGuard}\n${userMessage}`
    }
  }

  try {
    await session.prompt(finalMessage)
    const failure = runFailure(session)
    if (failure) {
      console.error(`\n[error] ${failure}`)
      process.exitCode = 1
    } else {
      const text = session.getLastAssistantText()
      if (options.quiet && text) console.log(text)
      process.exitCode = 0
    }
  } finally {
    session.dispose()
  }
}

async function main() {
  let options
  try {
    options = parseArgs(process.argv.slice(2))
  } catch (error) {
    console.error(error.message)
    console.error(USAGE)
    process.exit(2)
  }
  if (options.help) {
    console.log(USAGE)
    return
  }
  if (options.listSkills) {
    const skills = listSkills()
    if (!skills.length) {
      console.log(
        '还没有原型技能，请在对应原型智能体（prototype-*-agent/skills/<技能>/<版本>/SKILL.md）下添加',
      )
      return
    }
    for (const s of skills)
      console.log(
        `${s.agentId.padEnd(24)} ${s.kind.padEnd(14)} ${s.version.padEnd(8)} ${s.name}`,
      )
    return
  }

  let userMessage
  try {
    userMessage = buildUserMessage(options)
  } catch (error) {
    console.error(error.message)
    console.error(USAGE)
    process.exit(2)
  }

  const activeAgent = options.agent || 'prototype-agent'
  const modelRef = agentModelRef(activeAgent, options.model)
  if (!modelRef || !configuredModelExists(modelRef)) {
    console.error(
      `MODEL_UNAVAILABLE: 模型 ${modelRef || '(未设置)'} 不在共享 AI 配置中；` +
        '请在 Agent 配置中选择已存在的 provider/model。',
    )
    process.exit(2)
  }

  try {
    await preflight(options.python)
  } catch (error) {
    console.error(`环境检查失败：\n${error.message}`)
    process.exit(2)
  }

  try {
    // 已批准且有明确页面清单（非 --revise / --plan / --dry-run / --spec）时，走两阶段并发生成引擎
    const useConcurrent =
      options.approvePlan === true &&
      !options.plan &&
      !options.dryRun &&
      !options.revise &&
      !options.spec &&
      options.approvedPages.length > 0

    if (useConcurrent) {
      await runConcurrentGeneration(options)
      process.exitCode = 0
    } else {
      await runSingleSession(options, userMessage)
    }
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    if (/No API key found/i.test(message)) {
      const ref = agentModelRef('prototype-agent') || '<provider/model>'
      console.error(
        `[error] 所选模型没有可用凭据（当前默认：${ref}），请先在 Agent 配置中设置 API Key`,
      )
    } else {
      console.error(`[error] ${message}`)
    }
    process.exitCode = 1
  }
}

main()
