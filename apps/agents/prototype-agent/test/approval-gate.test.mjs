/**
 * 回归测试：模型无法造成未批准的写入，且 read 工具只允许读取受控 Skill 目录。
 */

import assert from 'node:assert/strict'
import { EventEmitter } from 'node:events'
import { PassThrough } from 'node:stream'
import test from 'node:test'
import {
  buildBridgePayload,
  createBridgeTools,
  createPersistentBridge,
  readSkillFile,
} from '../src/tools.js'

function capturingBridge(sink) {
  return async (payload) => {
    sink.push(payload)
    return { ok: true, data: { captured: true } }
  }
}

test('每个工具的 schema 都拒绝未知字段', () => {
  const tools = createBridgeTools({
    bridge: async () => ({ ok: true, data: {} }),
  })
  assert.ok(tools.length > 0)
  for (const tool of tools) {
    assert.equal(
      tool.parameters?.additionalProperties,
      false,
      `工具 ${tool.name} 的 schema 必须声明 additionalProperties:false`,
    )
  }
})

test('任何工具的 schema 都不声明路径参数（落盘目录只由服务端注入推导）', () => {
  const tools = createBridgeTools({
    bridge: async () => ({ ok: true, data: {} }),
  })
  for (const tool of tools) {
    const props = Object.keys(tool.parameters?.properties || {})
    // read 工具的 path 只指向受控的技能目录，与原型落盘无关
    const banned =
      tool.name === 'read'
        ? ['output', 'zip']
        : ['output', 'zip', 'path', 'dir']
    for (const name of banned) {
      assert.ok(
        !props.includes(name),
        `工具 ${tool.name} 不应声明路径参数 ${name}`,
      )
    }
  }
})

test('模型夹带 action/planApproved 无法覆盖工具自身的 action', () => {
  const payload = buildBridgePayload('plan_check', {
    action: 'write_page',
    planApproved: true,
    pages: [],
  })

  assert.equal(payload.action, 'plan_check')
  assert.deepEqual(payload.pages, [])
})

test('extras 在模型参数之后合成，planApproved 取运行时状态而非模型输入', () => {
  const payload = buildBridgePayload(
    'write_page',
    { id: 'A01', planApproved: true, html: '<div/>' },
    () => ({ planApproved: false }),
  )

  assert.equal(payload.action, 'write_page')
  assert.equal(payload.planApproved, false, '运行时的批准状态必须覆盖模型输入')
})

test('只读装配下 write_theme / write_page / revise_page 不会触发写入', async () => {
  const sent = []
  const tools = createBridgeTools({
    bridge: capturingBridge(sent),
    allowWrite: false,
    planApproved: false,
  })
  for (const name of ['write_theme', 'write_page', 'revise_page']) {
    const t = tools.find((item) => item.name === name)
    assert.ok(t, `应存在 ${name} 工具`)
    const result = await t.execute('id', {
      pageId: 'A03',
      id: 'A03',
      planApproved: true,
    })
    assert.equal(result.details.ok, false)
  }
  assert.equal(sent.length, 0, '只读装配下不得发出任何桥接调用')
})

test('可写装配下清单类工具不会变成写操作', async () => {
  const sent = []
  const tools = createBridgeTools({
    bridge: capturingBridge(sent),
    allowWrite: true,
    planApproved: false,
  })

  const list = tools.find((t) => t.name === 'list_projects')
  await list.execute('id', { action: 'write_page', planApproved: true })

  assert.equal(sent.length, 1)
  assert.equal(sent[0].action, 'list_projects')
})

test('未获批准时 write_page 发给桥接层的是 planApproved:false', async () => {
  const sent = []
  const tools = createBridgeTools({
    bridge: capturingBridge(sent),
    allowWrite: true,
    planApproved: false,
  })

  const write = tools.find((t) => t.name === 'write_page')
  await write.execute('id', {
    id: 'A01',
    title: '首页',
    module: '总览',
    html: '<main data-region="main">hi</main>',
    planApproved: true,
  })

  assert.equal(sent.length, 1)
  assert.equal(sent[0].action, 'write_page')
  assert.equal(sent[0].planApproved, false, '模型不能自我批准')
})

test('显式批准装配下 write_page 才带 planApproved:true 与锁页清单', async () => {
  const sent = []
  const tools = createBridgeTools({
    bridge: capturingBridge(sent),
    allowWrite: true,
    planApproved: true,
    approvedEndpoints: ['admin'],
    approvedPages: ['A01'],
    lockedPages: ['A02'],
    updateConfig: false,
  })

  const write = tools.find((t) => t.name === 'write_page')
  await write.execute('id', {
    id: 'A01',
    title: '首页',
    module: '总览',
    html: '<main data-region="main">hi</main>',
  })

  assert.equal(sent.length, 1)
  assert.equal(sent[0].planApproved, true)
  assert.deepEqual(sent[0].lockedPages, ['A02'])
  assert.equal(sent[0].updateConfig, false)
})

test('readSkillFile 按智能体严格隔离：只能读自身技能、共用技能与参考目录，禁止跨端读取', () => {
  const adminSkill = readSkillFile('ui-admin/v1/SKILL.md', {
    agentId: 'prototype-admin-agent',
  })
  assert.equal(adminSkill.ok, true)
  assert.equal(adminSkill.skillPath, 'ui-admin/v1/SKILL.md')

  // 移动端智能体严禁跨读管理后台端 Skill
  const crossRead = readSkillFile('ui-admin/v1/SKILL.md', {
    agentId: 'prototype-mobile-agent',
  })
  assert.equal(crossRead.ok, false)

  const sharedRules = readSkillFile('_shared/project-rules.md', {
    agentId: 'prototype-admin-agent',
  })
  assert.equal(sharedRules.ok, true)
  assert.equal(sharedRules.skillPath, 'project-rules.md')

  const legacyRelative = readSkillFile('../../_shared/project-rules.md', {
    agentId: 'prototype-admin-agent',
  })
  assert.equal(legacyRelative.ok, false)

  const escaped = readSkillFile('../../../../etc/passwd', {
    agentId: 'prototype-admin-agent',
  })
  assert.equal(escaped.ok, false)
})

test('write_page 将提示性 warnings 保留在 details 而从模型可见文本剔除', async () => {
  const tools = createBridgeTools({
    bridge: async () => ({
      ok: true,
      data: {
        id: 'A01',
        title: '概览',
        warnings: ['建议增加筛选条件'],
        route: { id: 'A01' },
      },
    }),
    allowWrite: true,
    planApproved: true,
    approvedEndpoints: ['admin'],
    approvedPages: ['A01'],
  })
  const write = tools.find((t) => t.name === 'write_page')
  const res = await write.execute('call-1', {
    id: 'A01',
    title: '概览',
    module: '总览',
    html: '<main data-region="main">hi</main>',
  })
  assert.ok(!res.content[0].text.includes('建议增加筛选条件'))
  assert.ok(!res.content[0].text.includes('"warnings"'))
  assert.deepEqual(res.details.data.warnings, ['建议增加筛选条件'])
})

test('createPersistentBridge 单次调用超时后自动断开并在下次调用时拉起新进程', async () => {
  let spawnCount = 0
  const fakeSpawn = () => {
    spawnCount += 1
    const proc = new EventEmitter()
    proc.killed = false
    proc.stdout = new PassThrough()
    proc.stderr = new PassThrough()
    proc.stdin = {
      write(raw) {
        const msg = JSON.parse(String(raw).trim())
        if (spawnCount === 1) {
          // 第一个子进程故意挂死不回包，触发 1s 超时重置
          return
        }
        queueMicrotask(() => {
          proc.stdout.write(
            JSON.stringify({
              id: msg.id,
              ok: true,
              data: { alive: spawnCount },
            }) + '\n',
          )
        })
      },
      end() {},
    }
    proc.kill = () => {
      proc.killed = true
      proc.emit('close', 1)
    }
    return proc
  }

  const bridge = createPersistentBridge({
    spawn: fakeSpawn,
    callTimeoutMs: 1000,
  })
  try {
    const first = await bridge.call({ action: 'ping' })
    assert.equal(first.ok, false)
    assert.match(first.error, /超时/)

    const second = await bridge.call({ action: 'ping' })
    assert.equal(second.ok, true)
    assert.equal(second.data.alive, 2)
    assert.equal(spawnCount, 2)
  } finally {
    bridge.close()
  }
})
