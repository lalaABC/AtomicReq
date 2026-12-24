import assert from 'node:assert/strict'
import test from 'node:test'
import { defaultTabForStage } from '../src/pages/projects/projectMeta.ts'
import {
  allProjectsHref,
  atomsHref,
  candidatesHref,
  directoryHref,
  modulesHref,
  parseRoute,
  projectHref,
  projectsHref,
  rulesHref,
  solutionsHref,
  WORKSPACE_TABS,
} from '../src/shell/router.ts'

const ROUTE_NAMES = [
  'projects',
  'projectsAll',
  'solutions',
  'modules',
  'atoms',
  'rules',
  'candidates',
  'directory',
  'project',
]

function routeNameOf(hash: string): string {
  const route = parseRoute(hash)
  assert.ok(
    ROUTE_NAMES.includes(route.name),
    `未知路由名 ${route.name}（来自 ${hash}）`,
  )
  return route.name
}

test('只在第一个问号处切分，查询串里再的问号不丢数据', () => {
  assert.deepEqual(parseRoute('#/projects?q=a?b'), {
    name: 'projectsAll',
    query: 'a?b',
  })
  assert.deepEqual(parseRoute('#/projects/all?q=医保?报销?流程'), {
    name: 'projectsAll',
    query: '医保?报销?流程',
  })
  assert.deepEqual(parseRoute('#/projects?q='), { name: 'projectsAll' })
  assert.deepEqual(parseRoute('#/projects/all'), { name: 'projectsAll' })
})

test('阶段默认标签：待审/已批准落定稿与管理，原型落页面原型，其余落功能清单', () => {
  for (const stage of ['review', 'pending_review', 'approved', 'locked'])
    assert.equal(defaultTabForStage(stage), 'review', stage)
  assert.equal(defaultTabForStage('prototyping'), 'proto')
  for (const stage of ['lead', 'scoping', 'evaluated', 'scope', ''])
    assert.equal(defaultTabForStage(stage), 'scope', stage)
})

test('非法百分号编码不抛异常，回退到原始项目 ID', () => {
  assert.doesNotThrow(() => parseRoute('#/projects/%E0%A4%A?tab=scope'))
  assert.deepEqual(parseRoute('#/projects/%E0%A4%A?tab=scope'), {
    name: 'project',
    projectId: '%E0%A4%A',
    tab: 'scope',
  })
  assert.doesNotThrow(() => parseRoute('#/projects/%'))
  assert.deepEqual(parseRoute('#/projects/%'), {
    name: 'project',
    projectId: '%',
    tab: 'scope',
  })
  assert.deepEqual(parseRoute('#/projects/%E4%B8%AD%E6%96%87'), {
    name: 'project',
    projectId: '中文',
    tab: 'scope',
  })
})

test('项目路由边界：缺参、非法 tab、空 tab 都落功能清单', () => {
  assert.deepEqual(parseRoute('#/projects/xxx'), {
    name: 'project',
    projectId: 'xxx',
    tab: 'scope',
  })
  assert.deepEqual(parseRoute('#/projects/xxx?tab=bogus'), {
    name: 'project',
    projectId: 'xxx',
    tab: 'scope',
  })
  assert.deepEqual(parseRoute('#/projects/xxx?tab='), {
    name: 'project',
    projectId: 'xxx',
    tab: 'scope',
  })
})

test('归档阶段与未知阶段一样默认落功能清单', () => {
  assert.equal(defaultTabForStage('archived'), 'scope')
})

test('*Href 生成的路径都能被 parseRoute 解析且归属一致', () => {
  const cases: Array<[string, string]> = [
    [directoryHref('industries'), 'solutions'],
    [directoryHref('modules'), 'modules'],
    [directoryHref('users'), 'directory'],
    [directoryHref('ai'), 'directory'],
  ]
  for (const [href, name] of cases) {
    assert.equal(routeNameOf(href), name, `${href} 应解析为 ${name}`)
  }
  assert.equal(parseRoute(directoryHref('users')).name, 'directory')
  assert.deepEqual(parseRoute(directoryHref('ai')), {
    name: 'directory',
    section: 'ai',
  })
})

test('既有路由行为回归：规则库、项目工作台与未知 hash', () => {
  assert.deepEqual(parseRoute('#/assets/rules'), { name: 'rules' })
  // 旧 ?tab=agent / ?tab=memory 不保留兼容分支：未知 tab 一律落到默认「功能清单」。
  assert.deepEqual(parseRoute('#/projects/xxx?tab=agent'), {
    name: 'project',
    projectId: 'xxx',
    tab: 'scope',
  })
  assert.deepEqual(parseRoute('#/projects/xxx?tab=memory'), {
    name: 'project',
    projectId: 'xxx',
    tab: 'scope',
  })
  assert.deepEqual(parseRoute('#/unknown/path'), { name: 'projects' })
  assert.deepEqual(parseRoute(''), { name: 'projects' })
  assert.deepEqual(parseRoute('#/home'), { name: 'projects' })
})

test('完整路由集合保持可用，且与导出的链接函数一致', () => {
  assert.deepEqual(WORKSPACE_TABS, [
    'scope',
    'mindmap',
    'doc',
    'proto',
    'artifacts',
    'review',
  ])
  const expectations: Array<[string, string]> = [
    ['#/home', 'projects'],
    ['#/projects/all', 'projectsAll'],
    ['#/assets/solutions', 'solutions'],
    ['#/assets/industries', 'solutions'],
    ['#/assets/modules', 'modules'],
    ['#/assets/atoms', 'atoms'],
    ['#/assets/rules', 'rules'],
    ['#/assets/promotions', 'candidates'],
    ['#/settings/users', 'directory'],
    ['#/settings/ai', 'directory'],
    ['#/projects/xxx?tab=artifacts', 'project'],
    ['#/projects/xxx?tab=review', 'project'],
  ]
  for (const [hash, name] of expectations) {
    assert.equal(routeNameOf(hash), name, `${hash} 应解析为 ${name}`)
  }
  assert.deepEqual(
    [
      projectsHref(),
      allProjectsHref(),
      solutionsHref(),
      modulesHref(),
      atomsHref(),
      rulesHref(),
      candidatesHref(),
      directoryHref('users'),
      directoryHref('ai'),
    ],
    [
      '#/home',
      '#/projects/all',
      '#/assets/solutions',
      '#/assets/modules',
      '#/atoms',
      '#/assets/rules',
      '#/candidates',
      '#/settings/users',
      '#/settings/ai',
    ],
  )
  assert.deepEqual(
    allProjectsHref('  医保  '),
    '#/projects/all?q=%E5%8C%BB%E4%BF%9D',
  )
  assert.deepEqual(projectHref('prj_1'), '#/projects/prj_1?tab=scope')
  assert.deepEqual(projectHref('prj_1', 'proto'), '#/projects/prj_1?tab=proto')
  assert.deepEqual(
    projectHref('prj_1', 'artifacts'),
    '#/projects/prj_1?tab=artifacts',
  )
  assert.deepEqual(parseRoute(projectHref('prj_1', 'artifacts')), {
    name: 'project',
    projectId: 'prj_1',
    tab: 'artifacts',
  })
  assert.deepEqual(parseRoute(projectHref('prj_1', 'proto')), {
    name: 'project',
    projectId: 'prj_1',
    tab: 'proto',
  })
  for (const tab of WORKSPACE_TABS) {
    assert.deepEqual(parseRoute(projectHref('prj_1', tab)), {
      name: 'project',
      projectId: 'prj_1',
      tab,
    })
  }
})
