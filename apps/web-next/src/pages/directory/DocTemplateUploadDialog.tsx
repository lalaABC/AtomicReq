import { Button, HStack, Text, Token, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Selector } from '@astryxdesign/core/Selector'
import { TextArea } from '@astryxdesign/core/TextArea'
import { TextInput } from '@astryxdesign/core/TextInput'
import { useRef, useState } from 'react'
import {
  type DocTemplateType,
  type DocTemplateValidateResponse,
  uploadDocTemplate,
  validateDocTemplate,
} from '../../api/docTemplates'

const DOC_TYPE_OPTIONS: Array<{ value: DocTemplateType; label: string }> = [
  { value: 'srs', label: '需求规格说明书' },
  { value: 'confirmation', label: '确认书' },
  { value: 'contract', label: '合同' },
  { value: 'other', label: '其他文档' },
]

export function DocTemplateUploadDialog({
  open,
  onClose,
  onUploaded,
}: {
  open: boolean
  onClose: () => void
  onUploaded: (message: string) => void
}) {
  const fileRef = useRef<HTMLInputElement | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [name, setName] = useState('')
  const [docType, setDocType] = useState<DocTemplateType>('srs')
  const [description, setDescription] = useState('')
  const [setDefault, setSetDefault] = useState(false)
  const [validating, setValidating] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [checkResult, setCheckResult] =
    useState<DocTemplateValidateResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  const reset = () => {
    setFile(null)
    setName('')
    setDocType('srs')
    setDescription('')
    setSetDefault(false)
    setCheckResult(null)
    setError(null)
    if (fileRef.current) fileRef.current.value = ''
  }

  const handleClose = () => {
    if (submitting) return
    reset()
    onClose()
  }

  const handleFileChange = async (nextFile: File | null) => {
    setFile(nextFile)
    setCheckResult(null)
    setError(null)
    if (!nextFile) return
    if (!nextFile.name.toLowerCase().endsWith('.docx')) {
      setError('仅支持上传 .docx 格式的 Word 文件')
      return
    }
    if (!name.trim()) {
      setName(nextFile.name.replace(/\.docx$/i, ''))
    }
    setValidating(true)
    try {
      const result = await validateDocTemplate(nextFile)
      setCheckResult(result)
      if (!result.valid) setError(result.error || '模板语法校验未通过')
    } catch (err) {
      setError(err instanceof Error ? err.message : '模板校验失败')
    } finally {
      setValidating(false)
    }
  }

  const handleSubmit = async () => {
    if (!file || !name.trim()) {
      setError('请选择 .docx 文件并填写模板名称')
      return
    }
    if (checkResult && !checkResult.valid) {
      setError(checkResult.error || '请先修复模板占位符语法错误')
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      const saved = await uploadDocTemplate({
        file,
        name: name.trim(),
        doc_type: docType,
        description: description.trim(),
        set_default: setDefault,
      })
      reset()
      onClose()
      onUploaded(`已上传模板：${saved.name}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : '上传失败，请重试')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog
      isOpen={open}
      onOpenChange={(next) => {
        if (!next) handleClose()
      }}
    >
      <DialogHeader
        title="上传 Word 模板"
        onOpenChange={(next) => {
          if (!next) handleClose()
        }}
      />
      <VStack gap={3}>
        {error && <Banner status="error" title={error} />}

        <VStack gap={1}>
          <Text type="supporting" weight="semibold">
            模板文件（.docx）
          </Text>
          <HStack gap={2} vAlign="center">
            <input
              ref={fileRef}
              type="file"
              accept=".docx"
              onChange={(e) =>
                void handleFileChange(e.target.files?.[0] ?? null)
              }
            />
            {validating && <Text type="supporting">校验中…</Text>}
          </HStack>
        </VStack>

        {checkResult?.valid && (
          <VStack gap={2}>
            <Banner
              status="success"
              title={`校验通过，识别到 ${checkResult.variables.length} 个占位符`}
            />
            {checkResult.variables.length > 0 && (
              <HStack gap={1} style={{ flexWrap: 'wrap' }}>
                {checkResult.variables.slice(0, 12).map((key) => (
                  <Token key={key} size="sm" label={`{{ ${key} }}`} />
                ))}
                {checkResult.variables.length > 12 && (
                  <Text type="supporting">
                    等 {checkResult.variables.length} 项
                  </Text>
                )}
              </HStack>
            )}
          </VStack>
        )}

        <TextInput
          label="模板名称"
          value={name}
          onChange={(value) => setName(value)}
          placeholder="例如：公司标准需求确认书"
          isRequired
        />

        <Selector
          label="文档类型"
          value={docType}
          onChange={(value) => setDocType(value as DocTemplateType)}
          options={DOC_TYPE_OPTIONS}
        />

        <TextArea
          label="备注说明"
          value={description}
          onChange={(value) => setDescription(value)}
          placeholder="选填：适用客户、版式特点"
          rows={2}
        />

        <CheckboxInput
          value={setDefault}
          onChange={(checked) => setSetDefault(checked)}
          label="设为该类型的默认导出模板"
        />

        <HStack hAlign="end" gap={2}>
          <Button variant="secondary" label="取消" onClick={handleClose} />
          <Button
            variant="primary"
            label={submitting ? '上传中…' : '确认上传'}
            isDisabled={!file || !name.trim() || validating || submitting}
            onClick={() => void handleSubmit()}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
