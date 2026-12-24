import { type ChangeEvent, useState } from 'react'

export type ImportedMinutesFile = {
  id: string
  name: string
  chunk: string
}

// 客户纪要导入：文本文件作为附件挂在抽屉里，发送时随消息一并提交
export function useMinutesImport({
  setText,
}: {
  setText: (value: string | ((prev: string) => string)) => void
}) {
  const [importNotice, setImportNotice] = useState<string | null>(null)
  const [importedFiles, setImportedFiles] = useState<ImportedMinutesFile[]>([])

  const handleImportMinutes = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setImportNotice(null)
    try {
      const content = (await file.text()).trim()
      if (!content) {
        setImportNotice(`文件「${file.name}」内容为空，未追加文本。`)
        return
      }
      const chunk = `【导入纪要：${file.name}】\n${content}`
      setImportedFiles((prev) => [
        ...prev,
        { id: `${Date.now()}-${file.name}`, name: file.name, chunk },
      ])
      // 官方 composer 要求输入框非空才能发送；空框时只补一句可改的指令，正文留在抽屉
      setText((prev) => prev.trim() || '请按导入的纪要装配需求。')
      setImportNotice(`已作为附件加入「${file.name}」，发送时随消息一并提交。`)
    } catch {
      setImportNotice(`读取文件「${file.name}」失败，请确认文件为纯文本编码。`)
    }
  }

  // 附件只存在于抽屉里，移除即不再随消息提交
  const removeImportedFile = (id: string) => {
    setImportedFiles((prev) => prev.filter((item) => item.id !== id))
  }

  return {
    importNotice,
    importedFiles,
    setImportedFiles,
    removeImportedFile,
    handleImportMinutes,
  }
}
