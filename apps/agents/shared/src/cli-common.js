/**
 * Agent CLI 公共工具。
 *
 * 仅依赖 Node 标准库与 ./config.js，给 estimate-cli.js / growth-cli.js /
 * requirement-cli.js 复用 stdin 读取、模型配置存在性检查、模型失败判定与
 * 单一 JSON 输出。行为与各 CLI 原有内联实现逐字节一致（输出、错误文案、退出码）。
 */
import { configuredModelExists } from './config.js'

/** 读取全部 stdin 为字符串（UTF-8），无数据时返回空串。 */
export function readStdin() {
  return new Promise((resolve, reject) => {
    let raw = ''
    process.stdin.setEncoding('utf8')
    process.stdin.on('data', (chunk) => {
      raw += chunk
    })
    process.stdin.on('end', () => resolve(raw))
    process.stdin.on('error', reject)
  })
}

/**
 * 从会话消息里找出最近一条 assistant 消息的失败原因。
 * 返回 null 表示未检测到失败；返回字符串为给调用方的错误文案。
 * 判定顺序保持与各 CLI 原有实现一致：error > length > aborted > 否则视为正常。
 */
export function modelFailure(session) {
  const messages = session.messages || []
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const message = messages[i]
    if (message?.role !== 'assistant') continue
    if (message.stopReason === 'error')
      return message.errorMessage || '模型请求失败'
    if (message.stopReason === 'length') return '模型输出被上限截断'
    if (message.stopReason === 'aborted') return '模型运行被中断'
    return null
  }
  return '模型没有产生任何回复'
}

/** 单一 JSON 结果输出（附换行）。各 CLI 用此保证输出格式一致。 */
export function writeJson(result) {
  process.stdout.write(`${JSON.stringify(result)}\n`)
}

export { configuredModelExists }
