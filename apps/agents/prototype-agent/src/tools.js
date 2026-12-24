/**
 * 原型生成智能体工具集（高保真 HTML 直接输出范式）。
 *
 * 模型按 Skill 规范直接产出项目主题 CSS（write_theme）与单页完整高保真 HTML
 * （write_page / revise_page）；后端 agent_bridge 负责审批门禁、安全净化、
 * data-region 校验、自动注入 data-page-id / 主题样式 / vendor / annotate.js，
 * 以及维护 config.js 路由与导航。
 */

import { spawn } from 'node:child_process'
import path from 'node:path'
import { Type } from 'typebox'
import { API_ROOT } from '../../shared/src/config.js'
import { readSkillFile } from './skill-files.js'

export {
  PROTOTYPE_REFERENCES_DIR,
  readSkillFile,
  SHARED_SKILLS_DIR,
} from './skill-files.js'

/**
 * 调用 Python 桥接层。stdin 写一条 JSON，stdout 读回一条 JSON。
 *
 * @param {Record<string, unknown>} payload
 * @param {{ pythonPath?: string }} [options]
 * @returns {Promise<{ ok: boolean, data?: any, error?: string }>}
 */
export function callBridge(payload, options = {}) {
  const python = options.pythonPath || process.env.PROTOTYPE_PYTHON || 'python3'

  return new Promise((resolve) => {
    const child = spawn(python, ['-m', 'app.prototype.agent_bridge'], {
      cwd: API_ROOT,
      env: { ...process.env, PYTHONPATH: API_ROOT },
      stdio: ['pipe', 'pipe', 'pipe'],
    })

    let stdout = ''
    let stderr = ''
    child.stdout.setEncoding('utf8')
    child.stderr.setEncoding('utf8')
    child.stdout.on('data', (chunk) => {
      stdout += chunk
    })
    child.stderr.on('data', (chunk) => {
      stderr += chunk
    })

    child.on('error', (error) => {
      resolve({ ok: false, error: `无法启动 Python 桥接：${error.message}` })
    })
    child.on('close', () => {
      try {
        resolve(JSON.parse(stdout))
      } catch {
        resolve({
          ok: false,
          error: `桥接返回无法解析：${stdout.slice(0, 400) || stderr.slice(0, 400) || '（空输出）'}`,
        })
      }
    })

    child.stdin.end(JSON.stringify(payload))
  })
}

/**
 * 在整次原型并发生成期间复用单个常驻 Python 桥接进程（--stdio NDJSON），
 * 避免每页读写都冷启动 python3，并保证并发写页按序排队处理与超时自愈重启。
 */
export function createPersistentBridge(options = {}) {
  const python = options.pythonPath || process.env.PROTOTYPE_PYTHON || 'python3'
  const spawnChild = options.spawn || spawn
  const callTimeoutMs = Math.max(1000, Number(options.callTimeoutMs) || 30_000)

  let child = null
  let seq = 0
  let closed = false
  let buffer = ''
  let stderrTail = ''
  const pending = new Map()
  let chain = Promise.resolve()

  const failAll = (reason) => {
    for (const entry of pending.values()) {
      clearTimeout(entry.timer)
      entry.resolve({ ok: false, error: reason })
    }
    pending.clear()
  }

  const killChild = () => {
    if (!child) return
    const target = child
    child = null
    try {
      target.stdin.end()
    } catch {
      // ignore
    }
    if (!target.killed) {
      try {
        target.kill()
      } catch {
        // ignore
      }
    }
  }

  const ensureChild = () => {
    if (child && !child.killed) return child
    buffer = ''
    stderrTail = ''
    const proc = spawnChild(
      python,
      ['-u', '-m', 'app.prototype.agent_bridge', '--stdio'],
      {
        cwd: API_ROOT,
        env: { ...process.env, PYTHONPATH: API_ROOT },
        stdio: ['pipe', 'pipe', 'pipe'],
      },
    )
    proc.stdout.setEncoding('utf8')
    proc.stderr.setEncoding('utf8')
    proc.stderr.on('data', (chunk) => {
      stderrTail = (stderrTail + chunk).slice(-800)
    })
    proc.stdout.on('data', (chunk) => {
      buffer += chunk
      while (true) {
        const nl = buffer.indexOf('\n')
        if (nl < 0) break
        const line = buffer.slice(0, nl).trim()
        buffer = buffer.slice(nl + 1)
        if (!line) continue
        try {
          const msg = JSON.parse(line)
          const key = String(msg?.id ?? '')
          const entry = pending.get(key)
          if (entry) {
            pending.delete(key)
            clearTimeout(entry.timer)
            entry.resolve(msg)
          }
        } catch {
          // 忽略非协议杂音输出
        }
      }
    })
    proc.on('error', (error) => {
      if (child === proc) child = null
      failAll(`无法启动 Python 桥接：${error.message}`)
    })
    proc.on('close', () => {
      if (child === proc) child = null
      if (pending.size > 0) {
        failAll(`Python 常驻桥接意外退出：${stderrTail || '无额外输出'}`)
      }
    })
    child = proc
    return proc
  }

  const call = (payload) => {
    const task = chain.then(
      () =>
        new Promise((resolve) => {
          if (closed) {
            resolve({ ok: false, error: 'Python 桥接已关闭' })
            return
          }
          const proc = ensureChild()
          seq += 1
          const id = String(seq)
          const timer = setTimeout(() => {
            if (!pending.has(id)) return
            pending.delete(id)
            killChild()
            resolve({ ok: false, error: 'Python 桥接调用超时，已重置连接' })
          }, callTimeoutMs)
          pending.set(id, { resolve, timer })
          try {
            proc.stdin.write(JSON.stringify({ ...(payload || {}), id }) + '\n')
          } catch (error) {
            pending.delete(id)
            clearTimeout(timer)
            killChild()
            resolve({ ok: false, error: `写入桥接管道失败：${error.message}` })
          }
        }),
    )
    chain = task.catch(() => {})
    return task
  }

  const close = () => {
    if (closed) return
    closed = true
    failAll('Python 桥接已关闭')
    killChild()
  }

  return { call, close }
}

/** 统一的工具返回：既给模型可读文本，也给调用方结构化 details（非阻断 warnings 不传给模型以免诱发重复重绘）。 */
function toResult(result) {
  if (!result.ok) {
    return {
      content: [{ type: 'text', text: `调用失败：${result.error}` }],
      details: result,
    }
  }
  const data = result.data
  if (
    data &&
    typeof data === 'object' &&
    !Array.isArray(data) &&
    'warnings' in data
  ) {
    const { warnings: _omitted, ...cleanData } = data
    return {
      content: [{ type: 'text', text: JSON.stringify(cleanData, null, 2) }],
      details: result,
    }
  }
  return {
    content: [{ type: 'text', text: JSON.stringify(data, null, 2) }],
    details: result,
  }
}

const PlanPageSchema = Type.Object({
  id: Type.String({
    pattern: '^[AMCT]\\d{2}$',
    description: '页面编号，如 A01（后台）/ M01（移动）/ C01（大屏）',
  }),
  name: Type.String({ description: '中文页面名称' }),
  module: Type.String({ description: '所属模块，用于导航分组' }),
  channel: Type.Optional(
    Type.Union([
      Type.Literal('admin'),
      Type.Literal('mobile'),
      Type.Literal('screen'),
    ]),
  ),
  purpose: Type.Optional(
    Type.String({ description: '页面核心任务与布局要点' }),
  ),
  navHidden: Type.Optional(
    Type.Boolean({ description: '为 true 时不进左侧导航，如登录页' }),
  ),
})

const SharedComponentSchema = Type.Object({
  id: Type.String({
    description:
      '共用组件英文短横线标识，如 entity-header / item-card / status-badge / share-card / detail-sheet',
  }),
  name: Type.String({
    description: '中文组件名称，如 实体头卡 / 业务列表卡片 / 详情弹层',
  }),
  kind: Type.Optional(
    Type.String({
      description:
        '组件类型：block（区块） / card（卡片） / overlay（弹层） / util（交互工具）',
    }),
  ),
  usedBy: Type.Optional(
    Type.Array(Type.String(), {
      description:
        '复用该组件的页面 ID 列表，如 ["M01", "M02"] 或 ["A01", "A02"]',
    }),
  ),
  props: Type.Optional(
    Type.String({
      description:
        '调用方式或参数签名，如 ProtoKit.render("item-card", item) 或 data-component="entity-header"',
    }),
  ),
  description: Type.Optional(
    Type.String({ description: '组件职责与复用说明' }),
  ),
})

/**
 * 构造桥接层 payload：`action` 与 `extras` 始终后置覆盖，模型无法伪造批准状态。
 */
export function buildBridgePayload(toolAction, params, extras) {
  return {
    ...(params || {}),
    action: toolAction,
    ...(extras ? extras() : {}),
  }
}

export function createBridgeTools(options = {}) {
  const bridge = options.bridge || ((payload) => callBridge(payload, options))
  const allowWrite = options.allowWrite !== false
  const planApproved = options.planApproved === true
  const updateConfig = options.updateConfig !== false
  const approvedEndpoints = Array.isArray(options.approvedEndpoints)
    ? options.approvedEndpoints
    : []
  const approvedPages = Array.isArray(options.approvedPages)
    ? options.approvedPages
    : []
  const knownPages = Array.isArray(options.knownPages)
    ? options.knownPages
    : approvedPages
  const lockedPages = Array.isArray(options.lockedPages)
    ? options.lockedPages
    : []
  const targetRegion =
    typeof options.targetRegion === 'string' ? options.targetRegion.trim() : ''
  const onlyTools = Array.isArray(options.onlyTools)
    ? new Set(options.onlyTools)
    : null
  const agentId = String(options.agentId || '').trim() || 'prototype-agent'

  const tool = ({
    name,
    label,
    description,
    parameters,
    action,
    writes = false,
    run,
    extras,
  }) => ({
    name,
    label,
    description,
    parameters: { ...parameters, additionalProperties: false },
    execute: run
      ? async (_id, params) => run(params)
      : writes && !allowWrite
        ? async () => ({
            content: [
              {
                type: 'text',
                text: '当前为只读规划/预演模式，该写入工具已禁用。请只输出规划与校验结果。',
              },
            ],
            details: { ok: false, error: 'dry-run' },
          })
        : async (_id, params) =>
            toResult(await bridge(buildBridgePayload(action, params, extras))),
  })

  const allTools = [
    tool({
      name: 'read',
      label: '读取技能与规范',
      description:
        '读取当前智能体所属 Skill、共用规范及原型公共参考文件（如 _shared/project-rules.md、ui-media/v1/SKILL.md）。',
      action: null,
      parameters: Type.Object({
        path: Type.String({
          description:
            '规范文件路径：如 ui-admin/v1/SKILL.md、_shared/project-rules.md 或自定义 Skill 文件',
        }),
      }),
      run: (params) => {
        const result = readSkillFile(params.path, { agentId })
        return {
          content: [
            {
              type: 'text',
              text: result.ok ? result.text : `读取失败：${result.error}`,
            },
          ],
          details: result,
        }
      },
    }),
    tool({
      name: 'detect_endpoints',
      label: '识别业务端',
      description:
        '根据需求文本（可附页面清单）推断可审批业务端（仅返回 admin/mobile/screen），并产出假设与待确认问题。',
      action: 'detect_endpoints',
      parameters: Type.Object({
        text: Type.String({ description: '需求原文' }),
        pages: Type.Optional(Type.Array(PlanPageSchema)),
      }),
    }),
    tool({
      name: 'plan_check',
      label: '校验页面与共用组件规划',
      description:
        '在写文件前校验页面清单与跨页共用组件清单：检查页面 id 唯一、同端不重名、名称与 module 齐全，并向前端推送待确认页面与共用组件列表。',
      action: 'plan_check',
      parameters: Type.Object({
        pages: Type.Array(PlanPageSchema, { description: '待校验的页面清单' }),
        sharedComponents: Type.Optional(
          Type.Array(SharedComponentSchema, {
            description:
              '跨页复用的共用组件清单（多页项目应识别并抽离可复用区块、卡片、弹层与交互工具）',
          }),
        ),
      }),
    }),
    tool({
      name: 'write_components',
      label: '写入项目共用组件与共享数据',
      description:
        '生成并落盘当前项目专属的共享组件脚本（pages/components.js）与目录（components.json），' +
        '统一暴露 window.ProtoKit（含共享行业演示数据 ProtoKit.DATA、Light-DOM 共用组件渲染函数与自动挂载、toast/sheet 公共工具）。' +
        '服务端写页时自动内联到每页，保证多页样式、结构与演示数据严格一致。',
      action: 'write_components',
      writes: true,
      extras: () => ({ planApproved }),
      parameters: Type.Object({
        dataKeys: Type.Optional(
          Type.Array(Type.String(), {
            description:
              'window.ProtoKit.DATA 中暴露的共享数据键名，如 ["meta", "records", "categories"]',
          }),
        ),
        components: Type.Array(SharedComponentSchema, {
          description: '本次封装的共用组件清单（含调用方式与复用页面）',
        }),
        notes: Type.Optional(
          Type.String({ description: '共用组件调用约定与数据口径说明' }),
        ),
        js: Type.String({
          description:
            '纯原生自包含 JS（定义 window.ProtoKit，使用 Light-DOM 渲染并在 DOMContentLoaded 自动挂载 [data-component]；严禁 </script>、fetch、window.top/parent、localStorage、eval）',
        }),
      }),
    }),
    tool({
      name: 'write_theme',
      label: '写入项目共享主题样式',
      description:
        '生成并落盘当前项目专属的共享样式表（pages/theme.css），定义贴合本行业的色彩 CSS 变量、' +
        '字体层级、卡片/表格/表单/按钮/状态徽标/深色大屏面板基础样式。写页面前先调用一次，保证多页视觉统一且千项目千面。',
      action: 'write_theme',
      writes: true,
      extras: () => ({ planApproved }),
      parameters: Type.Object({
        projectName: Type.Optional(Type.String({ description: '项目名称' })),
        themeName: Type.String({
          description: '主题名称，如「冷链物流清冽蓝」「工业制造深海舱」',
        }),
        industry: Type.Optional(Type.String({ description: '所属行业' })),
        tokens: Type.Optional(
          Type.Record(Type.String(), Type.String(), {
            description: '主要设计令牌摘要（如 primary/accent/surface/border）',
          }),
        ),
        notes: Type.Optional(
          Type.String({ description: '简短视觉风格说明，供后续页面复用' }),
        ),
        css: Type.String({
          description:
            '完整共享 CSS 内容（含 :root 变量与通用组件样式，严禁 @import 或外链 URL）',
        }),
      }),
    }),
    tool({
      name: 'write_page',
      label: '写入单页高保真 HTML',
      description:
        '将单个高保真页面 HTML 落盘。服务端自动校验安全规则与 data-region 锚点，并自动注入 ' +
        'data-page-id、项目共享主题样式、共享组件包 window.ProtoKit、Lucide/FontAwesome/ECharts 本地资源与 annotate.js。' +
        '页面 HTML 必须职责单一、优先复用 ProtoKit 共用组件与共享数据、交互可点击、主要区块带 data-region 属性。',
      action: 'write_page',
      writes: true,
      extras: () => ({
        planApproved,
        approvedEndpoints,
        approvedPages,
        knownPages,
        lockedPages,
        updateConfig,
        enforceLayout: true,
      }),
      parameters: Type.Object({
        id: Type.String({
          description: '页面编号，如 A01 / M01 / C01，必须在已批准清单内',
        }),
        title: Type.String({ description: '中文页面标题' }),
        module: Type.String({ description: '所属导航模块名' }),
        channel: Type.Optional(
          Type.Union([
            Type.Literal('admin'),
            Type.Literal('mobile'),
            Type.Literal('screen'),
          ]),
        ),
        icon: Type.Optional(
          Type.String({
            description:
              '单页导航图标（推荐 Lucide 图标名，如 shopping-bag、clipboard-list、credit-card、user-round）',
          }),
        ),
        moduleIcon: Type.Optional(
          Type.String({ description: 'Font Awesome 图标类名' }),
        ),
        route: Type.Optional(Type.String({ description: '可选路由别名' })),
        navHidden: Type.Optional(
          Type.Boolean({ description: '登录页等不进导航时设 true' }),
        ),
        html: Type.String({
          description:
            '该页完整高保真 HTML（含页面局部样式与合法内存交互脚本；严禁外链、iframe、fetch、window.top、localStorage）',
        }),
      }),
    }),
    tool({
      name: 'read_page',
      label: '读取已有页面源码',
      description:
        '读取已有原型项目的指定页面 HTML 源码、项目共享 theme.css 与共用组件手册（window.ProtoKit），供单页局部修订或补画参考。',
      action: 'read_page',
      parameters: Type.Object({
        pageId: Type.String({ description: '页面编号，如 A01' }),
      }),
    }),
    tool({
      name: 'revise_page',
      label: '局部修订单页 HTML',
      description:
        '将修改后的完整单页 HTML 写回已有页面。必须先调用 read_page 读源码，仅修改目标 data-region 或用户提及内容，保留未提及区域原样。',
      action: 'revise_page',
      writes: true,
      extras: () => ({
        planApproved,
        lockedPages,
        approvedPages,
        knownPages,
        targetRegion,
        enforceLayout: true,
      }),
      parameters: Type.Object({
        pageId: Type.String({ description: '页面编号，如 A01' }),
        title: Type.Optional(Type.String({ description: '页面标题（可选）' })),
        module: Type.Optional(Type.String({ description: '所属模块（可选）' })),
        summary: Type.Optional(Type.String({ description: '本次修改简述' })),
        html: Type.String({ description: '修订后的完整单页 HTML' }),
      }),
    }),
    tool({
      name: 'revise_region',
      label: '精准修改页面单个区块',
      description:
        '仅替换已有页面中指定 data-region 区块的 HTML，其余区块物理保持不变。',
      action: 'revise_region',
      writes: true,
      extras: () => ({
        planApproved,
        lockedPages,
        approvedPages,
        knownPages,
        enforceLayout: true,
      }),
      parameters: Type.Object({
        pageId: Type.String({ description: '页面编号，如 A01' }),
        region: Type.String({
          description: '目标 data-region 名称，如 filter-bar',
        }),
        summary: Type.Optional(Type.String({ description: '本次修改简述' })),
        html: Type.String({
          description:
            '替换后的单个完整区块 HTML（根节点仍需保留相同的 data-region="..." 属性）',
        }),
      }),
    }),
    tool({
      name: 'inspect_project',
      label: '读取已有项目',
      description: '读出当前项目的路由、导航分组与主题摘要。',
      action: 'inspect_project',
      parameters: Type.Object({}),
    }),
    tool({
      name: 'read_project_memories',
      label: '查阅项目范围红线与既定决策',
      description:
        '只读本项目已生效的项目档案、已拍板决策、范围红线（本期明确不做）与已知悉豁免。' +
        '规划与生成页面时必须严守红线：红线里明确不做的内容严禁画进页面；豁免项不再当作缺口处理。',
      action: 'read_project_memories',
      parameters: Type.Object({
        query: Type.Optional(
          Type.String({ description: '按关键词检索记忆正文，可留空取目录' }),
        ),
        categories: Type.Optional(
          Type.Array(
            Type.Union([
              Type.Literal('fact'),
              Type.Literal('decision'),
              Type.Literal('exclusion'),
              Type.Literal('waiver'),
              Type.Literal('preference'),
            ]),
            { description: '按类别过滤' },
          ),
        ),
        limit: Type.Optional(
          Type.Number({ description: '召回条数，默认 10，最大 20' }),
        ),
      }),
    }),
    tool({
      name: 'list_projects',
      label: '列出项目',
      description: '仅在用户询问已有项目时调用；只列出本项目下的原型。',
      action: 'list_projects',
      parameters: Type.Object({}),
    }),
    tool({
      name: 'parse_spec',
      label: '解析规格 PDF',
      description: '从页面规格说明书 PDF 提取页面结构摘要，供后续生成参考。',
      action: 'parse_spec',
      parameters: Type.Object({
        pdf: Type.String({ description: 'PDF 绝对路径或 ~ 路径' }),
      }),
    }),
    tool({
      name: 'package_project',
      label: '打包离线原型',
      description: '把当前项目打成可双击 index.html 浏览的离线 ZIP 包。',
      action: 'package',
      writes: true,
      parameters: Type.Object({}),
    }),
  ]

  return onlyTools
    ? allTools.filter((item) => onlyTools.has(item.name))
    : allTools
}
