/**
 * 需求装配 CLI 的纯协议层：逐行读 stdin、工具请求/响应通道、模型提示词拼装。
 * 拆出来是为了可单测：不依赖 pi 运行时、不依赖 AI 配置，只用标准库。
 */

import readline from 'node:readline'

export {
  normalizeQuestions,
  normalizeRequirementResult,
  resolveRequirementPhase,
} from './question-protocol.js'

export const MAX_TOOL_ROUNDS = 8

/** 五个只读工具名：Node 注册与 tool_request 帧共用。 */
export const READ_ONLY_TOOL_NAMES = Object.freeze([
  'search_standard_assets',
  'get_asset_detail',
  'get_atom_dependencies',
  'inspect_project_scope',
  'read_project_memories',
])

/** 兜底正文补发规则：有可见正文时以正文为准，否则用 reply 补发一次。 */
export function reconcileVisibleReply(visibleText, fallbackReply) {
  const visible = String(visibleText || '')
  if (visible.trim()) return { reply: visible, emitText: null }
  const fallback = String(fallbackReply || '')
  if (!fallback.trim()) return { reply: null, emitText: null }
  return { reply: fallback, emitText: fallback }
}

/**
 * 落库正文与流式展示对账：模型没先输出正文时，把 reply 作为 delta 补发一次
 * 并用它覆盖落库正文；已有可见正文时保持正文为准。返回最终落库的 captured。
 */
export function applyVisibleReply(visibleText, captured, emit) {
  const reconciled = reconcileVisibleReply(visibleText, captured?.reply)
  if (reconciled.emitText) emit({ type: 'delta', text: reconciled.emitText })
  if (reconciled.reply === null) return captured
  return { ...captured, reply: reconciled.reply }
}

/**
 * 正文闸门：模型常常在查库前先吐一句过渡语（「我先查一下…」），
 * 这不是给商务的结论。首次工具调用之前的文字先暂存、不下发；首次工具
 * 调用之后实时放行正文。收尾时：查库后有正文则丢弃暂存，查库后没有
 * 正文则把暂存一次性放行（它可能是这一轮唯一的正文）；整轮没调工具同理。
 */
export function createTextGate() {
  let opened = false
  let emittedAfterTool = false
  let pending = ''
  return {
    onTool() {
      opened = true
    },
    /** 返回本轮要实时下发的文字；工具调用前恒为空串。 */
    onText(text) {
      const value = String(text || '')
      if (!value) return ''
      if (!opened) {
        pending += value
        return ''
      }
      // 纯空白照常放行，但不算「已有正文」，否则会误丢唯一正文。
      if (value.trim()) emittedAfterTool = true
      return value
    },
    /** 收尾阶段：查库后没有正文时把暂存交还；已有正文则丢弃暂存。 */
    flush() {
      const value = emittedAfterTool ? '' : pending
      pending = ''
      return value
    },
  }
}

/**
 * 一轮的正文出口：闸门 + delta 转发 + 兜底补发合成一个单元。
 * runAgent 只在 onTool / onText / flush / applyReply 四个事件点调用。
 */
export function createTurnText(emit) {
  const gate = createTextGate()
  const send = typeof emit === 'function' ? emit : () => {}
  let visible = ''
  return {
    onTool() {
      gate.onTool()
    },
    onText(text) {
      const out = gate.onText(text)
      if (!out) return
      visible += out
      send({ type: 'delta', text: out })
    },
    flush() {
      const out = gate.flush()
      if (!out) return
      visible += out
      send({ type: 'delta', text: out })
    },
    applyReply(captured) {
      return applyVisibleReply(visible, captured, send)
    },
    visibleText() {
      return visible
    },
  }
}

/** 逐行读 stdin：首行 init，之后是 Python 回传的 tool_response。 */
export function createLineReader(input = process.stdin) {
  const buffered = []
  const waiters = []
  let closed = false
  const rl = readline.createInterface({ input })
  rl.on('line', (line) => {
    const waiter = waiters.shift()
    if (waiter) waiter(line)
    else buffered.push(line)
  })
  rl.on('close', () => {
    closed = true
    while (waiters.length) waiters.shift()(null)
  })
  return {
    next() {
      if (buffered.length) return Promise.resolve(buffered.shift())
      if (closed) return Promise.resolve(null)
      return new Promise((resolve) => waiters.push(resolve))
    },
    close() {
      rl.close()
      if (typeof input.destroy === 'function') input.destroy()
    },
  }
}

/**
 * 工具客户端：模型调用只读工具时发 tool_request，等待 Python 用同 id 的
 * tool_response 回应。单会话最多 maxRounds 次。
 */
export function createToolClient({
  reader,
  emit,
  maxRounds = MAX_TOOL_ROUNDS,
}) {
  const pending = new Map()
  const send =
    emit || ((record) => process.stdout.write(JSON.stringify(record) + '\n'))
  let seq = 0

  ;(async () => {
    while (true) {
      const line = await reader.next()
      if (!line) {
        // 宿主连接断开（Python 崩溃/被杀）：结算在途请求，别让模型无谓等待。
        const disconnected = { ok: false, error: '工具通道已关闭' }
        for (const resolve of pending.values()) resolve(disconnected)
        pending.clear()
        return
      }
      let record
      try {
        record = JSON.parse(line)
      } catch {
        continue
      }
      if (record?.type !== 'tool_response') continue
      const key = String(record.id ?? '')
      const resolve = pending.get(key)
      if (!resolve) continue
      pending.delete(key)
      resolve(record)
    }
  })()

  return {
    async call(name, args) {
      if (seq >= maxRounds) {
        return { ok: false, error: '本轮最多允许 ' + maxRounds + ' 次只读查询' }
      }
      seq += 1
      const id = String(seq)
      const answered = new Promise((resolve) => pending.set(id, resolve))
      send({ type: 'tool_request', id, name, args: args || {} })
      const record = await answered
      if (record?.ok !== true) {
        return { ok: false, error: String(record?.error || '工具执行失败') }
      }
      return { ok: true, data: record.data }
    },
  }
}

/** 把项目记忆目录（L0 红线全文 + L1 索引）拼进提示词；记忆缺失时返回空串。 */
export function buildMemoryCatalogSection(memoryCatalog) {
  if (!memoryCatalog || typeof memoryCatalog !== 'object') return ''
  const pinned = memoryCatalog.l0_pinned || {}
  const directory = Array.isArray(memoryCatalog.l1_directory)
    ? memoryCatalog.l1_directory
    : []
  if (
    !pinned.profile &&
    !pinned.exclusions?.length &&
    !pinned.waivers?.length &&
    !directory.length
  )
    return ''
  const lines = [
    '\n【项目记忆目录（已生效口径，必须严守；完整原文用 read_project_memories 查）】',
  ]
  if (pinned.profile?.content)
    lines.push(`- 项目档案：${pinned.profile.content}`)
  for (const item of pinned.exclusions || []) {
    lines.push(
      `- 范围红线（本期明确不做）：${item.title ? item.title + '：' : ''}${item.content}`,
    )
  }
  for (const item of pinned.waivers || []) {
    lines.push(
      `- 已知悉豁免（客户已确认接受，不再追问）：${item.title ? item.title + '：' : ''}${item.content}`,
    )
  }
  if (directory.length) {
    lines.push('- 已生效记忆索引：')
    for (const row of directory) {
      lines.push(`  · ${row.id} ${row.title || '(无标题)'}［${row.category}］`)
    }
    lines.push(
      '- 上面是索引，需要某条记忆的完整原文时调用 read_project_memories(ids=[...])；已生效决策严禁在澄清问题里重复问或给出矛盾口径。',
    )
  }
  return lines.join('\n')
}

export function buildPrompt(payload) {
  const project = payload.project || {}
  const catalog = payload.catalog || {}
  const solutions = Array.isArray(catalog.solutions) ? catalog.solutions : []
  const moduleScope = Array.isArray(payload.module_scope)
    ? payload.module_scope
    : []
  const flows = Array.isArray(payload.flows) ? payload.flows : []
  const history = Array.isArray(payload.history) ? payload.history : []
  const increment = payload.assembly_mode === 'increment'
  const lines = [
    `项目：${project.code || ''} ${project.name || ''}`.trim(),
    `本轮模式：${increment ? 'increment（增量）' : 'bootstrap（首轮建盘）'}`,
  ]
  if (project.industry) lines.push(`所属行业：${project.industry}`)
  if (Array.isArray(project.endpoints) && project.endpoints.length) {
    lines.push(`适用终端与业务端：${project.endpoints.join(' / ')}`)
  } else {
    lines.push(
      '适用终端与业务端：（尚未确认，请在澄清轮用 kind=endpoints 题卡确认）',
    )
  }
  if (Array.isArray(project.tech_stack) && project.tech_stack.length) {
    lines.push(`技术栈偏好：${project.tech_stack.join(' + ')}`)
  } else {
    lines.push(
      '技术栈偏好：（尚未确认，请在澄清轮用 kind=tech_stack 题卡确认）',
    )
  }
  const memorySection = buildMemoryCatalogSection(payload.memory_catalog)
  if (memorySection) lines.push(memorySection)
  if (solutions.length) {
    lines.push('\n【公司 L1 行业方案索引（可按编码调用查库工具展开）】')
    for (const s of solutions.slice(0, 40)) {
      lines.push(`- ${s.code} ${s.name}（行业：${s.industry_name || '通用'}）`)
    }
  }
  if (moduleScope.length) {
    lines.push(
      '\n【项目当前需求按模块计数（明细需调用 inspect_project_scope 查看）】',
    )
    for (const row of moduleScope.slice(0, 30)) {
      lines.push(`- ${row.module}：${row.count} 项`)
    }
  }
  if (flows.length) {
    lines.push('\n【项目已有流程】')
    for (const row of flows.slice(0, 20)) {
      const steps = Array.isArray(row.steps) ? row.steps.join(' → ') : ''
      lines.push(`- ${row.title || ''}［${row.status || 'draft'}］：${steps}`)
    }
  }
  if (history.length) {
    lines.push('\n最近对话（按时间顺序）：')
    for (const row of history.slice(-8)) {
      const role = row.role === 'user' ? '客户/商务' : '装配助手'
      lines.push(`${role}：${String(row.text || '').slice(0, 1000)}`)
    }
  }
  lines.push(`\n本次客户原话/补充：${String(payload.message || '')}`)
  lines.push(
    '\n请依据以上上下文按系统规范执行，并调用 submit_requirement_analysis 提交本轮结果。',
  )
  return lines.join('\n')
}
