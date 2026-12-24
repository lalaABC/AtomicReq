import {
  Button,
  Card,
  HStack,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { TextArea } from '@astryxdesign/core/TextArea'
import { useEffect, useRef, useState } from 'react'
import type { CandidateAcceptance, CandidateReviewItem } from '../../api/client'
import { ESTIMATE_ROLES, estimateRoleLabel } from '../projects/projectMeta'

type Props = {
  item: CandidateReviewItem
  codeError: string
  busy: boolean
  canSubmit: boolean
  confirmLabel?: string
  onCodeChange: () => void
  onCancel: () => void
  onConfirm: (draft: CandidateAcceptance) => void
}

export function CandidateReviewEditor({
  item,
  codeError,
  busy,
  canSubmit,
  confirmLabel = '确认采纳',
  onCodeChange,
  onCancel,
  onConfirm,
}: Props) {
  const draft = item.draft
  const codeField = useRef<HTMLInputElement>(null)
  const [code, setCode] = useState(draft.code ?? '')
  const [name, setName] = useState(draft.name ?? '')
  const [statement, setStatement] = useState(
    draft.statement || item.statement || item.raw_text,
  )
  const [hours, setHours] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      Object.entries(draft.estimate ?? {}).map(([role, value]) => [
        role,
        String(value),
      ]),
    ),
  )
  const [criteria, setCriteria] = useState<string[]>(() =>
    Array.isArray(draft.acceptance)
      ? draft.acceptance.map((entry) =>
          typeof entry === 'string' ? entry : JSON.stringify(entry),
        )
      : [],
  )
  const roles = [...new Set([...ESTIMATE_ROLES, ...Object.keys(hours)])]
  const includedHours = Object.entries(hours).filter(
    ([, value]) => value.trim() !== '',
  )
  const invalidHours = includedHours.some(
    ([, value]) => !Number.isFinite(Number(value)),
  )
  useEffect(() => {
    if (codeError && !busy) codeField.current?.focus()
  }, [codeError, busy])

  return (
    <Card padding={4}>
      <VStack gap={3}>
        <Text type="body" weight="semibold">
          采纳前核对 · {draft.name || item.statement || '待补草案'}
        </Text>
        <TextInput
          label="资产编码"
          ref={codeField}
          hasAutoFocus
          description="保存时去除首尾空格并转为大写。编码须为 2 至 64 个字符，可用字母、数字、连字符、下划线和点。"
          value={code}
          isDisabled={busy}
          status={codeError ? { type: 'error', message: codeError } : undefined}
          onChange={(value) => {
            setCode(value)
            onCodeChange()
          }}
        />
        <TextInput
          label="资产名称"
          value={name}
          isDisabled={busy}
          onChange={setName}
        />
        <TextArea
          label="需求描述"
          rows={2}
          value={statement}
          isDisabled={busy}
          onChange={setStatement}
        />
        <Text type="body" weight="semibold">
          岗位工时（小时）
        </Text>
        <HStack gap={2} wrap="wrap">
          {roles.map((role) => (
            <TextInput
              key={role}
              label={`${estimateRoleLabel(role)}工时`}
              value={hours[role] ?? ''}
              inputMode="decimal"
              isDisabled={busy}
              placeholder="未填写"
              status={
                hours[role]?.trim() && !Number.isFinite(Number(hours[role]))
                  ? { type: 'error', message: '请输入有效数字' }
                  : undefined
              }
              onChange={(value) =>
                setHours((current) => ({ ...current, [role]: value }))
              }
            />
          ))}
        </HStack>
        <Text type="body" weight="semibold">
          验收条件
        </Text>
        {criteria.length === 0 && <Text type="supporting">暂无验收条件</Text>}
        {criteria.map((criterion, index) => (
          <TextArea
            // biome-ignore lint/suspicious/noArrayIndexKey: 行只追加不删除且完全受控，无重排，下标即行稳定身份
            key={index}
            label={`验收条件 ${index + 1}`}
            rows={2}
            value={criterion}
            isDisabled={busy}
            onChange={(value) =>
              setCriteria((current) =>
                current.map((entry, position) =>
                  position === index ? value : entry,
                ),
              )
            }
          />
        ))}
        <HStack gap={2} wrap="wrap">
          <Button
            label="添加验收条件"
            size="sm"
            isDisabled={busy}
            onClick={() => setCriteria([...criteria, ''])}
          />
          <Button label="取消核对" isDisabled={busy} onClick={onCancel} />
          <Button
            label={confirmLabel}
            variant="primary"
            isLoading={busy}
            isDisabled={
              !canSubmit ||
              busy ||
              !!codeError ||
              !code.trim() ||
              !name.trim() ||
              !statement.trim() ||
              invalidHours
            }
            onClick={() =>
              onConfirm({
                code,
                name,
                statement,
                module_path: draft.module_path || item.module_path || '未分类',
                domain: draft.domain,
                estimate: Object.fromEntries(
                  includedHours.map(([role, value]) => [role, Number(value)]),
                ),
                acceptance: criteria.filter(
                  (criterion) => criterion.trim() !== '',
                ),
              })
            }
          />
        </HStack>
      </VStack>
    </Card>
  )
}
