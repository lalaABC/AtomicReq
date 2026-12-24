import {
  Button,
  Card,
  Heading,
  HStack,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { useState } from 'react'
import { login, type UserInfo } from '../../api/client'

type Props = {
  onLoggedIn: (user: UserInfo) => void
}

export function LoginPage({ onLoggedIn }: Props) {
  const [tenantCode, setTenantCode] = useState('default')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit() {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const result = await login(tenantCode.trim(), email.trim(), password)
      onLoggedIn(result.user)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : '请稍后重试')
    } finally {
      setBusy(false)
    }
  }

  return (
    <VStack padding={10} gap={4}>
      <HStack hAlign="center">
        <Card padding={4} width={420}>
          <VStack gap={4}>
            <VStack gap={1}>
              <Heading level={2}>AtomicReq</Heading>
              <Text type="supporting">需求资产工作台</Text>
            </VStack>

            <TextInput
              label="租户编码"
              value={tenantCode}
              onChange={setTenantCode}
              autoComplete="organization"
            />
            <TextInput
              label="账号或邮箱"
              value={email}
              onChange={setEmail}
              autoComplete="username"
            />
            <TextInput
              label="密码"
              type="password"
              value={password}
              onChange={setPassword}
              onEnter={submit}
              autoComplete="current-password"
            />

            {error && <Text type="supporting">登录失败：{error}</Text>}

            <Button
              label={busy ? '登录中…' : '登录'}
              variant="primary"
              isLoading={busy}
              onClick={() => void submit()}
            />
          </VStack>
        </Card>
      </HStack>
    </VStack>
  )
}
