// 说明：本脚本按分支当时的「候选复核」页面编写，选择器依赖「刷新队列」「核对」「已裁决记录」等文案。
// 合入 main 后待审工作台已改为「入库待审」（队列目录 + 审阅台 + 「审核历史流水」/「已裁决记录与更正」页签），
// 下列选择器需按新界面重新定位后才能继续用于人工验收。
;async (page) => {
  const { origin, hostname } = await page.evaluate(() => ({
    origin: window.location.origin,
    hostname: window.location.hostname,
  }))
  if (!['localhost', '127.0.0.1'].includes(hostname))
    throw new Error('请打开本地 web-next')
  const user = {
    id: 'ui-reviewer',
    role: 'pm',
    display_name: '复核测试',
    tenant_id: 'ui',
  }
  const candidate = {
    id: 'ui-candidate',
    review_status: 'pending',
    confidence: 0.9,
    draft: {
      code: 'UI-REVIEW',
      name: '测试草案',
      statement: '候选描述',
      estimate: { frontend: 17.5 },
      acceptance: ['保留这项条件'],
    },
  }
  let listFailed = false
  let items = []
  let reads = 0
  let acceptCalls = 0
  let finishReview
  const reviewGate = new Promise((resolve) => {
    finishReview = resolve
  })
  await page.route('**/api/v1/**', async (route) => {
    const path = route.request().url().split('?')[0]
    if (path.endsWith('/auth/login'))
      return route.fulfill({ json: { access_token: 'ui-token', user } })
    if (path.endsWith('/auth/me')) return route.fulfill({ json: user })
    if (path.endsWith('/projects'))
      return route.fulfill({ json: { total: 0, items: [] } })
    if (path.endsWith('/atoms/facets'))
      return route.fulfill({
        json: {
          total: 0,
          families: [],
          roles: [],
          terminals: [],
          industries: [],
        },
      })
    if (path.endsWith('/agent/questions/summary'))
      return route.fulfill({
        json: { projects_with_questions: 0, total_questions: 0 },
      })
    if (path.endsWith('/candidates')) {
      reads++
      return listFailed
        ? route.fulfill({
            status: 503,
            json: { error: { message: '列表暂不可读' } },
          })
        : route.fulfill({ json: { total: items.length, items } })
    }
    if (path.endsWith('/accept')) {
      acceptCalls++
      await reviewGate
      items = []
      return route.fulfill({
        status: 409,
        json: {
          error: {
            code: 'CANDIDATE_ALREADY_REJECTED',
            message: '该候选已驳回',
            details: {
              review_status: 'rejected',
              available_actions: [],
              next_action: 'refresh_candidates',
            },
          },
        },
      })
    }
    if (path.endsWith('/draft')) {
      return route.fulfill({
        status: 502,
        json: { error: { code: 'MODEL_UNAVAILABLE', message: '模型暂不可用' } },
      })
    }
    throw new Error(`意外的测试请求 ${path}`)
  })

  await page.goto(`${origin}/#/projects`)
  await page.getByLabel('邮箱').fill('reviewer@example.test')
  await page.getByLabel('密码').fill('ui-fixture')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page
    .getByText('新方案与资产入库待审', { exact: true })
    .locator('../..')
    .getByText('0', { exact: true })
    .waitFor()
  items = [candidate]
  const beforeEntry = reads
  await page.getByRole('button', { name: '去候选复核' }).click()
  await page.getByText('测试草案', { exact: true }).waitFor()
  if (reads !== beforeEntry + 1) throw new Error('入页没有重读共享队列')
  const draftInput = page.getByLabel('项目定稿需求 / 客户原话')
  await draftInput.fill('读取失败时保留的原文')
  const inspect = page.getByRole('button', { name: '核对', exact: true })
  await inspect.click()
  const code = page.getByLabel('资产编码', { exact: true })
  const hours = page.getByLabel('前端工时', { exact: true })
  const criterion = page.getByLabel('验收条件 1', { exact: true })
  if (
    (await code.inputValue()) !== 'UI-REVIEW' ||
    (await hours.inputValue()) !== '17.5' ||
    (await criterion.inputValue()) !== '保留这项条件'
  )
    throw new Error('核对表单与草案不符')
  await code.fill('UI-AMENDED')
  await criterion.fill('人工更正后的条件')
  listFailed = true
  await page.getByRole('button', { name: '刷新队列' }).click()
  await page.getByText('候选读取失败', { exact: true }).waitFor()
  listFailed = false
  await page.getByRole('button', { name: '重新读取' }).click()
  await page.getByText('测试草案', { exact: true }).waitFor()
  if ((await draftInput.inputValue()) !== '读取失败时保留的原文')
    throw new Error('读取重试丢失了草稿')
  if (
    (await code.inputValue()) !== 'UI-AMENDED' ||
    (await criterion.inputValue()) !== '人工更正后的条件'
  )
    throw new Error('刷新重置了核对字段')

  const accept = page.getByRole('button', { name: '确认采纳', exact: true })
  const reject = page.getByRole('button', { name: '驳回', exact: true })
  await Promise.all([
    page.waitForRequest('**/ui-candidate/accept'),
    accept.click(),
  ])
  await reject.and(page.locator(':disabled, [aria-disabled="true"]')).waitFor()
  finishReview()
  await page.getByText('该候选已驳回，请查看最新队列。').waitFor()
  await page.getByText('暂无待复核候选', { exact: true }).waitFor()
  if (acceptCalls !== 1) throw new Error('冲突后重放了写入')

  items = [{ ...candidate, available_actions: ['reject'] }]
  await page.getByRole('button', { name: '刷新队列' }).click()
  await page.getByText('测试草案', { exact: true }).waitFor()
  if (!(await inspect.isDisabled()) || (await reject.isDisabled()))
    throw new Error('按钮与服务端动作不符')
  await draftInput.fill('保留待核对的原文')
  await page.getByRole('button', { name: '生成候审草案' }).click()
  await page.getByText('模型暂不可用', { exact: true }).waitFor()
  if ((await draftInput.inputValue()) !== '保留待核对的原文')
    throw new Error('模型失败后草稿丢失')
  return '列表失败恢复、旧响应、提交互斥、冲突刷新、服务端动作和失败草稿均通过'
}
