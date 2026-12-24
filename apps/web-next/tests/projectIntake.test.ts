import assert from 'node:assert/strict'
import test from 'node:test'
import {
  composeIntakeBrief,
  defaultProjectCode,
  parseBriefLocally,
} from '../src/pages/projects/projectIntake.ts'

test('本地识别客户原话：抽出项目名、客户、行业与使用端', () => {
  const parsed = parseBriefLocally(
    '星河餐饮集团，要做点餐与排队平台，支持微信小程序和总部管理后台',
  )
  assert.equal(parsed.customer, '星河餐饮集团')
  assert.equal(parsed.industry, '连锁餐饮与门店管理')
  assert.ok(parsed.name?.includes('平台'))
  assert.deepEqual(parsed.endpoints, ['PC Web 管理后台', '微信小程序'])
})

test('原话为空时返回空集合，不臆造默认值', () => {
  const parsed = parseBriefLocally('   ')
  assert.deepEqual(parsed, {
    portals: [],
    endpoints: [],
    userGroups: [],
    techStack: [],
    noBackend: false,
  })
})

test('本地识别技术栈线索：语言框架、客户端与管理端', () => {
  const parsed = parseBriefLocally(
    '客户要做微信小程序，后端用 Python FastAPI，管理端用 Vue 3，客户端走原生小程序',
  )
  assert.deepEqual(parsed.techStack, [
    'Python (FastAPI)',
    '微信小程序原生',
    'Vue 3',
  ])
})

test('首轮上下文包含使用端与技术栈，并把原话附在后面', () => {
  const brief = composeIntakeBrief({
    customerName: '星河集团',
    industry: '连锁餐饮与门店管理',
    endpoints: ['PC Web 管理后台', '微信小程序'],
    techStack: ['PHP', 'Uni-app', 'Vue 3'],
    rawBrief: '客户想做门店订货平台',
  })
  assert.match(brief, /^【项目上下文】/)
  assert.match(brief, /客户名称：星河集团/)
  assert.match(brief, /适用终端：PC Web 管理后台 \/ 微信小程序/)
  assert.match(brief, /技术栈偏好：PHP \+ Uni-app \+ Vue 3/)
  assert.ok(brief.endsWith('客户想做门店订货平台'))
})

test('项目编号按 PRJ-日期-三位随机数生成', () => {
  assert.match(defaultProjectCode(), /^PRJ-\d{8}-\d{3}$/)
})
