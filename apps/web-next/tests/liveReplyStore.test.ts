import assert from 'node:assert/strict'
import test from 'node:test'

// liveReplyStore 使用 window.setTimeout / window.clearTimeout
Object.defineProperty(globalThis, 'window', {
  configurable: true,
  value: {
    setTimeout: globalThis.setTimeout.bind(globalThis),
    clearTimeout: globalThis.clearTimeout.bind(globalThis),
  },
})

const store = await import(
  '../src/pages/projects/agent-panel/liveReplyStore.ts'
)

test('flushLiveReply 立即刷出未满 80ms 的尾部增量，finishLiveReply 保留内容供交接追平', () => {
  store.resetLiveReply()
  assert.equal(store.getSnapshot(), '')
  assert.equal(store.getHasReplySnapshot(), false)
  assert.equal(store.getStreamEndedSnapshot(), false)

  store.appendLiveDelta('第一段')
  store.appendLiveDelta('尾部')
  // 80ms 定时器尚未触发前，snapshot 仍为空
  assert.equal(store.getSnapshot(), '')

  store.flushLiveReply()
  assert.equal(store.getSnapshot(), '第一段尾部')
  assert.equal(store.getHasReplySnapshot(), true)
  assert.equal(store.getStreamEndedSnapshot(), false)

  store.finishLiveReply()
  assert.equal(store.getStreamEndedSnapshot(), true)
  assert.equal(store.getSnapshot(), '第一段尾部')

  store.resetLiveReply()
  assert.equal(store.getSnapshot(), '')
  assert.equal(store.getHasReplySnapshot(), false)
  assert.equal(store.getStreamEndedSnapshot(), false)
})

test('新 delta 到来时重置 streamEnded，避免上一轮残留状态提前结束', () => {
  store.resetLiveReply()
  store.appendLiveDelta('初稿')
  store.finishLiveReply()
  assert.equal(store.getStreamEndedSnapshot(), true)

  store.appendLiveDelta('续写')
  assert.equal(store.getStreamEndedSnapshot(), false)
  store.flushLiveReply()
  assert.equal(store.getSnapshot(), '初稿续写')
  store.resetLiveReply()
})
