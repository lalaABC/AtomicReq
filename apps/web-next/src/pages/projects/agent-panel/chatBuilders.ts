import type { AssemblyRun } from '../../../api/client'
import { type ExtractedFlow, extractFlowsFromText } from '../flowchartParser'
import { runSummary } from './helpers'

export type ChatMessageItem = {
  id: string
  role: 'user' | 'assistant'
  text: string
  at: string | null
  run?: AssemblyRun
}

export function buildChatMessages(runs: AssemblyRun[]): ChatMessageItem[] {
  const messages: ChatMessageItem[] = []
  for (const run of [...runs].reverse()) {
    messages.push({
      id: `user-${run.id}`,
      role: 'user',
      text: run.input_text,
      at: run.created_at,
    })
    messages.push({
      id: `assistant-${run.id}`,
      role: 'assistant',
      text: runSummary(run),
      at: run.created_at,
      run,
    })
  }
  return messages
}

/**
 * 助手消息有没有可展示的内容：正文、流程图、候选清单三者只要有一项就渲染。
 * 三者都没有（例如正常状态却没有正文的轮次）就不渲染气泡，避免留一个空壳。
 */
export function hasAssistantContent(
  message: ChatMessageItem,
  flows: ExtractedFlow[],
  showCandidates: boolean,
): boolean {
  return message.text.trim() !== '' || flows.length > 0 || showCandidates
}

export function buildFlowsByRunId(
  runs: AssemblyRun[],
): Map<string, ExtractedFlow[]> {
  const map = new Map<string, ExtractedFlow[]>()
  for (const run of runs) {
    const extracted = extractFlowsFromText(runSummary(run))
    if (extracted.length > 0) {
      map.set(run.id, extracted)
    }
  }
  return map
}
