import {
  Button,
  Center,
  Heading,
  HStack,
  Icon,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Squares2X2Icon } from '@heroicons/react/24/outline'
import { useState } from 'react'
import { login, type UserInfo } from '../../api/client'
import { loginStyles } from './loginPageStyles'

type Props = {
  onLoggedIn: (user: UserInfo) => void
}

export function LoginPage({ onLoggedIn }: Props) {
  const [tenantCode, setTenantCode] = useState('default')
  const [showTenant, setShowTenant] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit() {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const result = await login(
        tenantCode.trim() || 'default',
        email.trim(),
        password,
      )
      onLoggedIn(result.user)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : '请稍后重试')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Center xstyle={loginStyles.page}>
      {/* 动态柔光背景层 */}
      <VStack gap={0} aria-hidden="true" xstyle={loginStyles.bgLayer}>
        <VStack gap={0} xstyle={loginStyles.bgOrbBlue} />
        <VStack gap={0} xstyle={loginStyles.bgOrbIndigo} />
        <VStack gap={0} xstyle={loginStyles.bgOrbCyan} />
        <VStack gap={0} xstyle={loginStyles.bgDotGrid} />
      </VStack>

      <VStack gap={0} xstyle={loginStyles.cardWrap}>
        <VStack gap={0} xstyle={loginStyles.splitCard}>
          <VStack gap={0} xstyle={loginStyles.splitGrid}>
            {/* 左栏：品牌视觉区 */}
            <VStack gap={0} xstyle={loginStyles.brandPane}>
              <VStack
                gap={0}
                aria-hidden="true"
                xstyle={loginStyles.brandGridOverlay}
              />
              <VStack gap={4} xstyle={loginStyles.brandContent}>
                <HStack gap={3} vAlign="center">
                  <VStack gap={0} xstyle={loginStyles.logoMark}>
                    <Icon icon={Squares2X2Icon} size="sm" color="inherit" />
                  </VStack>
                  <VStack gap={0}>
                    <Heading level={4} xstyle={loginStyles.brandTitle}>
                      AtomicReq
                    </Heading>
                    <Text type="supporting" xstyle={loginStyles.brandSubtitle}>
                      软件需求与交付平台
                    </Text>
                  </VStack>
                </HStack>

                <Heading level={2} xstyle={loginStyles.brandHeadline}>
                  从原始需求到可交付方案，一个工作台完成
                </Heading>
              </VStack>
            </VStack>

            {/* 右栏：登录表单 */}
            <VStack gap={0} xstyle={loginStyles.formPane}>
              <VStack gap={4} xstyle={loginStyles.formInner}>
                <VStack gap={1}>
                  <Heading level={2}>登录</Heading>
                  <Text type="supporting" color="secondary">
                    使用工作空间账号进入
                  </Text>
                </VStack>

                <VStack gap={3}>
                  <TextInput
                    label="账号或邮箱"
                    placeholder="请输入账号或邮箱"
                    size="lg"
                    value={email}
                    onChange={(value) => {
                      setEmail(value)
                      if (error) setError('')
                    }}
                    autoComplete="username"
                  />
                  <TextInput
                    label="密码"
                    placeholder="请输入密码"
                    type="password"
                    size="lg"
                    value={password}
                    onChange={(value) => {
                      setPassword(value)
                      if (error) setError('')
                    }}
                    onEnter={submit}
                    autoComplete="current-password"
                  />

                  {showTenant ? (
                    <TextInput
                      label="租户编码"
                      placeholder="default"
                      size="lg"
                      value={tenantCode}
                      onChange={setTenantCode}
                      autoComplete="organization"
                    />
                  ) : (
                    <HStack hAlign="end">
                      <Button
                        label={`切换租户（当前：${tenantCode || 'default'}）`}
                        variant="ghost"
                        size="sm"
                        onClick={() => setShowTenant(true)}
                      />
                    </HStack>
                  )}
                </VStack>

                {error && (
                  <Banner status="error" title="登录失败" description={error} />
                )}

                <Button
                  label={busy ? '登录中…' : '登录'}
                  variant="primary"
                  size="lg"
                  isLoading={busy}
                  xstyle={loginStyles.fullWidth}
                  onClick={() => void submit()}
                />
              </VStack>
            </VStack>
          </VStack>
        </VStack>
      </VStack>
    </Center>
  )
}
