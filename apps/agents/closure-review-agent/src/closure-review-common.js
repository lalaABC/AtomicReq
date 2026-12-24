/** 闭环审核各模块共享的错误类型、工具名与轻量类型判断。 */

export const TOOL_NAME = 'submit_closure_review'

export class ReviewError extends Error {}

export function isPlainObject(value) {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}
