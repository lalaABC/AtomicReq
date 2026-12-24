import type { ChatComposerInputHandle } from '@astryxdesign/core/Chat'
import { useQueryClient } from '@tanstack/react-query'
import {
  type ChangeEvent,
  type RefObject,
  useEffect,
  useEffectEvent,
  useRef,
  useState,
  useSyncExternalStore,
} from 'react'
import { useChatOutbox } from '../../../api/chatOutbox'
import {
  ApiError,
  type ChatRequest,
  createAssemblyRun,
  type ProjectDetail,
  request,
  type SearchHit,
  streamRequirementChat,
} from '../../../api/client'
import { projectKey } from '../../../api/queryKeys'
import { refreshConfirmationViews } from '../scope/confirmationCache'
import { newIdempotencyKey } from './helpers'
import {
  appendLiveDelta,
  consumeEarlyAnswers,
  finishLiveReply,
  flushLiveReply,
  getHasReplySnapshot,
  resetLiveReply,
  setLiveQuestions,
  subscribe as subscribeLiveReply,
  updateLiveThinking,
  upsertLiveToolCall,
} from './liveReplyStore'
import { buildQuestionAnswerBody } from './questionCards'
import type { AssemblyRuns } from './useAssemblyRuns'
import { type ImportedMinutesFile, useMinutesImport } from './useMinutesImport'

// 纪要导入附件类型在 ./useMinutesImport.ts，这里保持原导出位置不变
export type { ImportedMinutesFile } from './useMinutesImport'

export type ChatComposerState = {
  text: string
  setText: (value: string) => void
  sending: boolean
  // 是否有实时回复正文（正文本身在 liveReplyStore 里，不进上层 state）
  hasLiveReply: boolean
  /** 刚发出、还没落库的消息，用于发送即显示自己的气泡；落库后按幂等键让位。 */
  sentMessage: {
    text: string
    idempotencyKey: string
    at: string
  } | null
  latestLiveRunId: string | null
  submitTick: number
  copiedMessageId: string | null
  sendError: string | null
  setSendError: (value: string | null) => void
  sendErrorCode: string | null
  setSendErrorCode: (value: string | null) => void
  failedText: string
  setFailedText: (value: string) => void
  pendingKey: string | null
  setPendingKey: (value: string | null) => void
  /** 未确认送达的续聊请求（幂等键已落 sessionStorage），用于失败后原键重试。 */
  pendingChats: ChatRequest[]
  retryPendingChat: (body: ChatRequest) => Promise<void>
  submit: (raw?: string, initialKey?: string) => Promise<void>
  openManual: (value: string) => void
  manualOpen: boolean
  setManualOpen: (value: boolean) => void
  manualText: string
  manualAction: string
  setManualAction: (value: string) => void
  manualObject: string
  setManualObject: (value: string) => void
  manualFields: string
  setManualFields: (value: string) => void
  manualConstraints: string
  setManualConstraints: (value: string) => void
  submitManual: () => Promise<void>
  copyAssistantMessage: (id: string, content: string) => Promise<void>
  handleImportMinutes: (event: ChangeEvent<HTMLInputElement>) => Promise<void>
  importedFiles: ImportedMinutesFile[]
  removeImportedFile: (id: string) => void
  importNotice: string | null
  openAtomPicker: () => void
  atomPickerOpen: boolean
  setAtomPickerOpen: (value: boolean) => void
  fillPromptIntoComposer: (snippet: string) => void
  fillAtomIntoComposer: (hit: SearchHit) => void
}

export function useChatComposer({
  project,
  userId,
  setActionError,
  onRunSubmitted,
  composerInputRef,
  runsQuery,
}: {
  project: ProjectDetail
  userId: string
  setActionError: (message: string | null) => void
  onRunSubmitted: (runId: string) => void
  composerInputRef: RefObject<ChatComposerInputHandle | null>
  runsQuery: AssemblyRuns['runsQuery']
}): ChatComposerState {
  const queryClient = useQueryClient()
  const startedBrief = useRef(false)
  const [submitTick, setSubmitTick] = useState(0)
  const [text, setText] = useState(
    () =>
      sessionStorage.getItem(`atomicreq_brief:${userId}:${project.id}`) ?? '',
  )
  const [sending, setSending] = useState(false)
  // 正文增量全部交给模块级 store，这里只订阅“有没有实时回复”这一位布尔，
  // 因此一次 run 最多只会让上层工作台多渲染两次（首段文本到达 / 清空）
  const hasLiveReply = useSyncExternalStore(
    subscribeLiveReply,
    getHasReplySnapshot,
  )
  const [sentMessage, setSentMessage] =
    useState<ChatComposerState['sentMessage']>(null)
  const [latestLiveRunId, setLatestLiveRunId] = useState<string | null>(null)
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null)
  const [sendError, setSendError] = useState<string | null>(null)
  const [sendErrorCode, setSendErrorCode] = useState<string | null>(null)
  const [failedText, setFailedText] = useState('')
  const [pendingKey, setPendingKey] = useState<string | null>(null)
  const outbox = useChatOutbox(userId, project.id)
  const [manualOpen, setManualOpen] = useState(false)
  const [manualText, setManualText] = useState('')
  const [manualAction, setManualAction] = useState('create')
  const [manualObject, setManualObject] = useState('订单')
  const [manualFields, setManualFields] = useState('')
  const [manualPermission, setManualPermission] = useState('')
  const [manualConstraints, setManualConstraints] = useState('')
  const {
    importNotice,
    importedFiles,
    setImportedFiles,
    removeImportedFile,
    handleImportMinutes,
  } = useMinutesImport({ setText })
  const [atomPickerOpen, setAtomPickerOpen] = useState(false)

  useEffect(() => {
    if (text)
      sessionStorage.setItem(`atomicreq_brief:${userId}:${project.id}`, text)
    else sessionStorage.removeItem(`atomicreq_brief:${userId}:${project.id}`)
  }, [project.id, userId, text])

  const openManual = (value: string) => {
    setManualText(value)
    setManualAction('create')
    setManualObject('订单')
    setManualFields('')
    setManualPermission('')
    setManualConstraints('')
    setManualOpen(true)
  }

  const splitManualValues = (value: string) =>
    value
      .split(/[、,，；;\n]/)
      .map((item) => item.trim())
      .filter(Boolean)

  const submitManual = async () => {
    const value = manualText.trim()
    if (!value || sending) return
    const key = newIdempotencyKey()
    const config: Record<string, unknown> = { object: manualObject }
    const fieldKey = manualAction === 'view_list' ? 'columns' : 'fields'
    if (manualFields.trim()) config[fieldKey] = splitManualValues(manualFields)
    if (manualConstraints.trim()) {
      config.constraints = splitManualValues(manualConstraints)
    }
    if (manualAction === 'export') config.format = 'xlsx'
    setSending(true)
    setSendError(null)
    try {
      const result = await createAssemblyRun(project.id, value, key, {
        action: manualAction,
        object: manualObject,
        config,
        permissions: splitManualValues(manualPermission),
      })
      setManualOpen(false)
      setText('')
      setImportedFiles([])
      setFailedText('')
      setPendingKey(null)
      setLatestLiveRunId(result.run.id)
      onRunSubmitted(result.run.id)
      queryClient.setQueryData(['assembly-run', result.run.id], result)
      await queryClient.invalidateQueries({
        queryKey: ['assembly-runs', project.id],
      })
    } catch (error) {
      setSendError(
        error instanceof Error ? error.message : '装配请求失败，请稍后重试',
      )
      setSendErrorCode(error instanceof ApiError ? (error.code ?? null) : null)
    } finally {
      setSending(false)
    }
  }

  const submit = async (raw?: string, initialKey?: string) => {
    // 输入框只放用户打的字；附件在抽屉里，提交时再拼进消息体
    const value = [(raw ?? text).trim(), ...importedFiles.map((f) => f.chunk)]
      .filter(Boolean)
      .join('\n\n')
    if (!value || sending || project.revision_locked) return
    const key = initialKey ?? pendingKey ?? newIdempotencyKey()
    // 先落 outbox 再发：失败或刷新后仍能用同一把幂等键原样重试
    outbox.save({
      project_id: project.id,
      message: value,
      idempotency_key: key,
    })
    setSubmitTick((previous) => previous + 1)
    setPendingKey(key)
    // 发送即显示自己的气泡；等同一幂等键的 run 落库后让位给真实消息
    setSentMessage({
      text: value,
      idempotencyKey: key,
      at: new Date().toISOString(),
    })
    setSending(true)
    setSendError(null)
    setSendErrorCode(null)
    resetLiveReply()
    try {
      await streamRequirementChat(project.id, value, key, {
        onDelta: appendLiveDelta,
        onThinking: updateLiveThinking,
        onToolCall: upsertLiveToolCall,
        onQuestionsReady: setLiveQuestions,
        // 流一开始就把 latestLiveRunId 指向本轮，避免流式期间把上一轮已落库
        // 的回复误判为本轮实时气泡而隐藏。这个 id 只是去重提示：幂等命中
        // 已有 run 时，下面的 onRun 会用 done 事件里的权威 run.id 覆盖它。
        onRunStart: (runId) => setLatestLiveRunId(runId),
        onRun: async (result) => {
          outbox.acknowledge(key)
          flushLiveReply()
          setText('')
          setImportedFiles([])
          setFailedText('')
          setPendingKey(null)
          setLatestLiveRunId(result.run.id)
          onRunSubmitted(result.run.id)
          queryClient.setQueryData(['assembly-run', result.run.id], result)
          const earlyAnswers = consumeEarlyAnswers()
          const earlyEntries = Object.entries(earlyAnswers)
          if (earlyEntries.length > 0) {
            await Promise.allSettled(
              earlyEntries.map(([idx, answer]) =>
                request(
                  `/projects/${project.id}/confirmation-questions/${result.run.id}/${idx}`,
                  {
                    method: 'PATCH',
                    body: JSON.stringify(buildQuestionAnswerBody(answer)),
                  },
                ),
              ),
            )
          }
          await Promise.all([
            queryClient.invalidateQueries({
              queryKey: ['assembly-runs', project.id],
            }),
            queryClient.invalidateQueries({
              queryKey: projectKey(project.id),
            }),
            refreshConfirmationViews(queryClient, project.id),
          ])
          setSentMessage(null)
          if (getHasReplySnapshot()) {
            finishLiveReply()
          } else {
            resetLiveReply()
          }
        },
      })
    } catch (error) {
      resetLiveReply()
      setSentMessage(null)
      setSendError(
        error instanceof Error ? error.message : '装配请求失败，请稍后重试',
      )
      setSendErrorCode(error instanceof ApiError ? (error.code ?? null) : null)
      setFailedText(value)
      setText(value)
    } finally {
      setSending(false)
    }
  }

  const retryPendingChat = async (body: ChatRequest) => {
    await submit(body.message, body.idempotency_key)
  }

  const sendInitialBrief = useEffectEvent((message: string) => {
    void submit(message, `brief:${project.id}`)
  })
  // biome-ignore lint/correctness/useExhaustiveDependencies: project.id 是切换项目后重试发简报的故意触发器，卫语句本身不读它，删掉会改变副作用时机
  useEffect(() => {
    if (
      !project.initial_brief ||
      project.revision_locked ||
      !runsQuery.isSuccess ||
      runsQuery.data?.length ||
      startedBrief.current
    )
      return
    startedBrief.current = true
    sendInitialBrief(project.initial_brief)
  }, [
    project.id,
    project.initial_brief,
    project.revision_locked,
    runsQuery.data,
    runsQuery.isSuccess,
  ])

  const openAtomPicker = () => {
    setAtomPickerOpen(true)
  }

  const fillPromptIntoComposer = (snippet: string) => {
    setText((prev) => (prev.trim() ? `${prev.trimEnd()}\n${snippet}` : snippet))
    window.setTimeout(() => {
      composerInputRef.current?.focus()
    }, 60)
  }

  const fillAtomIntoComposer = (hit: SearchHit) => {
    const snippet = `请装配标准功能 [${hit.code}] ${hit.name}${hit.statement ? `（${hit.statement}）` : ''}`
    fillPromptIntoComposer(snippet)
  }

  const copyAssistantMessage = async (id: string, content: string) => {
    try {
      await navigator.clipboard.writeText(content)
      setCopiedMessageId(id)
      window.setTimeout(() => {
        setCopiedMessageId((cur) => (cur === id ? null : cur))
      }, 1800)
    } catch {
      setActionError('浏览器未授予剪贴板权限，请手动复制回复文本。')
    }
  }

  return {
    text,
    setText,
    sending,
    hasLiveReply,
    sentMessage,
    latestLiveRunId,
    submitTick,
    copiedMessageId,
    sendError,
    setSendError,
    sendErrorCode,
    setSendErrorCode,
    failedText,
    setFailedText,
    pendingChats: outbox.pending,
    retryPendingChat,
    pendingKey,
    setPendingKey,
    submit,
    openManual,
    manualOpen,
    setManualOpen,
    manualText,
    manualAction,
    setManualAction,
    manualObject,
    setManualObject,
    manualFields,
    setManualFields,
    manualConstraints,
    setManualConstraints,
    submitManual,
    copyAssistantMessage,
    handleImportMinutes,
    importedFiles,
    removeImportedFile,
    importNotice,
    openAtomPicker,
    atomPickerOpen,
    setAtomPickerOpen,
    fillPromptIntoComposer,
    fillAtomIntoComposer,
  }
}
