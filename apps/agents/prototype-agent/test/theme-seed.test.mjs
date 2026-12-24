import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { readAgentSkillDigest } from '../../shared/src/skills-loader.js'
import {
  buildComponentsJs,
  buildThemeCss,
  COMPONENTS_CATALOG,
  extractSeedData,
  pickIndustryPalette,
} from '../src/theme-seed.js'

test('pickIndustryPalette 按行业关键词选色板并回退默认色板', () => {
  assert.equal(
    pickIndustryPalette('冷链仓储平台', '医药检验调度').industry,
    '医疗健康',
  )
  assert.equal(
    pickIndustryPalette('优鲜商城', '生鲜下单团购').industry,
    '新零售与电商',
  )
  assert.equal(
    pickIndustryPalette('通用工作台', '日常协作').industry,
    '通用数字业务',
  )
})

test('buildThemeCss 与 buildComponentsJs 产出安全、含暗黑变量和 ProtoKit 底座的脚本与样式', () => {
  const palette = pickIndustryPalette('电商商城', '商品订单')
  const css = buildThemeCss(palette)
  assert.ok(css.includes('--radius-card: 12px'))
  assert.ok(css.includes('[data-theme="dark"]'))
  assert.ok(css.includes('.sheet') && css.includes('visibility: hidden'))
  assert.ok(!css.includes('@import') && !css.includes('</style'))

  const js = buildComponentsJs('优鲜商城')
  assert.ok(js.includes('window.ProtoKit'))
  assert.ok(js.includes('openSheet'))
  assert.ok(js.includes('statusBadge'))
  assert.ok(!js.includes('localStorage') && !js.includes('</script'))
  assert.ok(COMPONENTS_CATALOG.length >= 3)
})

test('readAgentSkillDigest 全文注入、互不串台且即时响应各自开关与目录增删', () => {
  const emptyAiDir = fs.mkdtempSync(
    path.join(os.tmpdir(), 'atomicreq-skill-live-'),
  )
  try {
    // 即使 prototype-agent 关掉 ui-mobile，也绝不能影响 prototype-mobile-agent
    fs.writeFileSync(
      path.join(emptyAiDir, 'skills-state.json'),
      JSON.stringify({
        'prototype-agent': { 'ui-mobile': false },
      }),
    )
    const mobileDigest = readAgentSkillDigest('prototype-mobile-agent', {
      aiConfigDir: emptyAiDir,
    })
    assert.ok(
      mobileDigest.includes('常见页面形态与 `data-region`'),
      '应包含 mobile-rules.md 末尾章节',
    )
    assert.ok(
      mobileDigest.includes('审批与人工精修锁'),
      '应包含 project-rules.md 末尾章节',
    )
    assert.ok(
      mobileDigest.includes('lucide-icons.md'),
      '应包含 Lucide 图标参考文档',
    )
    assert.ok(!mobileDigest.includes('ui-admin/v1/SKILL.md'))
    assert.ok(!mobileDigest.includes('ui-screen/v1/SKILL.md'))
    assert.ok(!mobileDigest.includes('已截断'))
    assert.ok(!mobileDigest.includes('## 1. 产物目录结构'))
    assert.ok(!mobileDigest.includes('## 2. 三端业务端与页面编号前缀'))

    // 写入停用开关，同一进程内再次调用应立刻生效，不得返回旧缓存
    fs.writeFileSync(
      path.join(emptyAiDir, 'skills-state.json'),
      JSON.stringify({
        'prototype-mobile-agent': { 'ui-mobile': false },
      }),
    )
    const afterDisable = readAgentSkillDigest('prototype-mobile-agent', {
      aiConfigDir: emptyAiDir,
    })
    assert.ok(!afterDisable.includes('ui-mobile/v1/SKILL.md'))
    assert.ok(afterDisable.includes('project-rules.md'))
  } finally {
    fs.rmSync(emptyAiDir, { recursive: true, force: true })
  }
})

test('pickIndustryPalette 支持教育与企业服务行业色板且 extractSeedData 注入 ProtoKit.DATA', () => {
  assert.equal(
    pickIndustryPalette('启智教研平台', '在线课程学员报名').industry,
    '教育与知识服务',
  )
  assert.equal(
    pickIndustryPalette('星云协同 OA', '人事考勤薪酬工单协同').industry,
    '企业服务与协同',
  )

  const seed = extractSeedData(
    '智慧校园',
    '业务模块：课程中心、教务审核\n- 精选课程推荐 [课程中心/mobile] | 状态:已上架/草稿\n- 退费工单审批 [教务审核/admin] | 状态:待审核/已退费',
    '教育与知识服务',
  )
  assert.equal(seed.projectName, '智慧校园')
  assert.equal(seed.industry, '教育与知识服务')
  assert.deepEqual(seed.modules, ['课程中心', '教务审核'])
  assert.ok(seed.items.length >= 2)
  assert.ok(
    seed.items.some((x) => x.id === 'BIZ-001' && x.title === '精选课程推荐'),
  )

  const js = buildComponentsJs('智慧校园', seed)
  assert.ok(js.includes('DATA: {'))
  assert.ok(js.includes('"industry":"教育与知识服务"'))
})
