// 说明：本脚本按分支当时的「候选复核」页面编写，选择器依赖「刷新队列」「核对」「已裁决记录」等文案。
// 合入 main 后待审工作台已改为「入库待审」（队列目录 + 审阅台 + 「审核历史流水」/「已裁决记录与更正」页签），
// 下列选择器需按新界面重新定位后才能继续用于人工验收。
;async (page) => {
  const origin = new URL(page.url()).origin
  if (!['127.0.0.1', 'localhost'].includes(new URL(origin).hostname))
    throw new Error('需要本机验收环境')
  const checked = async (response, status) => {
    if (response.status() !== status)
      throw new Error(
        `预期 ${status}，收到 ${response.status()}：${response.url()}`,
      )
    return response.json()
  }
  const button = (tab, name) => tab.getByRole('button', { name, exact: true })
  const clickRequest = async (tab, pattern, control) => {
    const [response] = await Promise.all([
      tab.waitForResponse(pattern),
      control.click(),
    ])
    return response
  }
  const entry = `${origin}/#/candidates`
  const queue = await clickRequest(
    page,
    '**/api/v1/candidates?**',
    button(page, '刷新队列'),
  )
  const authorization = await queue.request().headerValue('authorization')
  const identity = await page.request.get(`${origin}/api/v1/auth/me`, {
    headers: { authorization },
  })
  const user = await checked(identity, 200)
  if (!user.tenant_code.startsWith('qa-'))
    throw new Error('请使用专用 qa- 合成租户登录')
  const name = `更正验收 ${Date.now()}`
  await page.getByLabel('项目定稿需求 / 客户原话').fill(name)
  const created = await checked(
    await clickRequest(
      page,
      '**/candidates/draft',
      button(page, '生成候审草案'),
    ),
    200,
  )
  const listRow = (tab) => tab.getByRole('row').filter({ hasText: name })
  const first = await checked(
    await clickRequest(page, '**/reject', button(listRow(page), '驳回')),
    200,
  )
  if (first.id !== created.id) throw new Error('首次裁决未关联本次候选')
  const inspect = async (tab) => {
    await button(tab, '已裁决记录').click()
    return checked(
      await clickRequest(tab, '**/decision', button(listRow(tab), '查看裁决')),
      200,
    )
  }
  const original = await inspect(page)
  const prepare = async (tab) => {
    await button(tab, '人工更正').click()
    const reason = tab.getByLabel('更正理由', { exact: true })
    await reason.fill('  ')
    if (!(await button(tab, '确认更正并创建草稿').isDisabled()))
      throw new Error('空理由可提交')
    await reason.fill('已核对补充验收记录')
  }
  await prepare(page)
  const second = await page.context().newPage()
  try {
    await second.goto(entry)
    const stale = await inspect(second)
    if (stale.version !== original.version)
      throw new Error('两个标签页未读到相同版本')
    await prepare(second)
    const accepted = await checked(
      await clickRequest(
        page,
        '**/corrections',
        button(page, '确认更正并创建草稿'),
      ),
      200,
    )
    const requests = []
    second.on('request', (request) => {
      const path = new URL(request.url()).pathname
      if (path.endsWith('/decision') || path.endsWith('/corrections'))
        requests.push(`${request.method()} ${path.split('/').pop()}`)
    })
    const refreshed = second.waitForResponse('**/decision')
    const conflict = await checked(
      await clickRequest(
        second,
        '**/corrections',
        button(second, '确认更正并创建草稿'),
      ),
      409,
    )
    if (
      conflict.error.code !== 'CANDIDATE_DECISION_STALE' ||
      (await checked(await refreshed, 200)).version !== accepted.version
    )
      throw new Error('过期更正恢复失败')
    await button(second, '人工更正').waitFor()
    if (requests.join(',') !== 'POST corrections,GET decision')
      throw new Error('过期页面重放了写请求')
    const versions = [original, accepted]
    for (const [label, reason] of [
      ['归档', '重新核对后撤回采纳'],
      ['恢复', '复验通过，恢复同一草稿'],
    ]) {
      await button(page, '人工更正').click()
      await page.getByLabel('更正理由', { exact: true }).fill(reason)
      versions.push(
        await checked(
          await clickRequest(
            page,
            '**/corrections',
            button(page, `确认更正并${label}草稿`),
          ),
          200,
        ),
      )
    }
    const last = versions.at(-1)
    if (
      versions
        .slice(1)
        .some(
          (detail) =>
            detail.asset.id !== accepted.asset.id ||
            detail.asset.version_id !== accepted.asset.version_id,
        )
    )
      throw new Error('草稿或版本发生重复创建')
    if (
      versions.map((detail) => detail.asset?.status || '无').join(',') !==
      '无,draft,archived,draft'
    )
      throw new Error('关联资产状态不同步')
    if (
      last.history.map((record) => record.id).join(',') !==
      versions.map((detail) => detail.version).join(',')
    )
      throw new Error('审计版本链不一致')
    const assetRead = await clickRequest(
      page,
      `**/atoms/${accepted.asset.id}`,
      button(page, '查看关联资产'),
    )
    if (
      (await checked(assetRead, 200)).current_version.id !==
      accepted.asset.version_id
    )
      throw new Error('抽屉所示资产版本与裁决不符')
    await page.keyboard.press('Escape')
    await page
      .getByText('复验通过，恢复同一草稿', { exact: true })
      .first()
      .waitFor()
    return {
      candidate: first.id,
      asset: last.asset.id,
      asset_version: last.asset.version_id,
      stale: requests,
      history: last.history.map(
        ({ id, previous_decision_id, to_status, reason }) => ({
          id,
          previous_decision_id,
          to_status,
          reason,
        }),
      ),
    }
  } finally {
    await second.close()
  }
}
