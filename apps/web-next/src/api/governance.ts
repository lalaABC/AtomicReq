import { governanceRequest } from './governanceClient'

export type DataScope = 'own' | 'department' | 'all'

export const DATA_SCOPE_OPTIONS: ReadonlyArray<{
  value: DataScope
  label: string
  description: string
}> = [
  {
    value: 'own',
    label: '仅本人',
    description: '仅查看与操作本人创建或参与的售前项目',
  },
  {
    value: 'department',
    label: '本部门',
    description: '可查看与协作本部门 / 本组的全部售前项目',
  },
  {
    value: 'all',
    label: '全公司',
    description: '可查看与治理全公司范围内的全部售前项目与资产',
  },
]

const DATA_SCOPE_RANK: Record<DataScope, number> = {
  own: 1,
  department: 2,
  all: 3,
}

export function dataScopeLabel(scope: string | null | undefined): string {
  if (scope === 'all') return '全公司'
  if (scope === 'department') return '本部门'
  return '仅本人'
}

export function mergeMaxDataScope(
  scopes: Array<string | undefined>,
): DataScope {
  let best: DataScope = 'own'
  for (const raw of scopes) {
    if (raw === 'own' || raw === 'department' || raw === 'all') {
      if (DATA_SCOPE_RANK[raw] > DATA_SCOPE_RANK[best]) {
        best = raw
      }
    }
  }
  return best
}

export interface PermissionItem {
  code: string
  label: string
  domain: string
  description?: string
}

export interface PermissionDomainGroup {
  domain: string
  label: string
  permissions: PermissionItem[]
}

export const CANONICAL_PERMISSION_DOMAINS: PermissionDomainGroup[] = [
  {
    domain: 'project',
    label: '项目与工作空间',
    permissions: [
      {
        code: 'project.view',
        label: '查看项目',
        domain: 'project',
        description: '查看可见范围内的售前项目与详情',
      },
      {
        code: 'project.create',
        label: '创建项目',
        domain: 'project',
        description: '新建售前项目工作空间或从行业方案起盘',
      },
      {
        code: 'project.edit',
        label: '编辑项目',
        domain: 'project',
        description: '修改项目基础信息、成员与阶段',
      },
      {
        code: 'project.delete',
        label: '归档/删除项目',
        domain: 'project',
        description: '归档或清理售前项目',
      },
    ],
  },
  {
    domain: 'agent',
    label: 'AI 需求沟通与装配',
    permissions: [
      {
        code: 'agent.chat',
        label: '智能体对话',
        domain: 'agent',
        description: '在沟通台向需求装配智能体发送需求与追问',
      },
      {
        code: 'agent.adopt',
        label: '采纳装配方案',
        domain: 'agent',
        description: '确认、微调并同步智能体生成的候选方案',
      },
    ],
  },
  {
    domain: 'workspace',
    label: '方案清单与客户原型',
    permissions: [
      {
        code: 'scope.edit',
        label: '编辑方案清单',
        domain: 'workspace',
        description: '维护项目需求条目与规则流程配置（不含工时）',
      },
      {
        code: 'estimate.edit',
        label: '维护需求工时',
        domain: 'workspace',
        description: '手工修改需求的五岗位预估工时',
      },
      {
        code: 'scope.export',
        label: '导出交付文档',
        domain: 'workspace',
        description: '导出需求方案文档、清单与工时表',
      },
      {
        code: 'prototype.generate',
        label: '生成客户原型',
        domain: 'workspace',
        description: '触发原型生成智能体绘制与批注重绘',
      },
      {
        code: 'prototype.lock',
        label: '人工精修锁',
        domain: 'workspace',
        description: '锁定或解锁人工精修的客户原型页面',
      },
    ],
  },
  {
    domain: 'review',
    label: '定稿锁版与工时评审',
    permissions: [
      {
        code: 'review.submit',
        label: '提交定稿送审',
        domain: 'review',
        description: '清零必答问题后发起定稿锁版送审及开启修订',
      },
      {
        code: 'review.approve',
        label: '核定工时与审批',
        domain: 'review',
        description: '核定五岗位工时、批准锁版放行或驳回重改',
      },
    ],
  },
  {
    domain: 'asset',
    label: '标准资产库与入库成长',
    permissions: [
      {
        code: 'asset.view',
        label: '查看标准资产',
        domain: 'asset',
        description: '浏览行业方案、功能模块、标准功能、规则与流程库',
      },
      {
        code: 'asset.edit',
        label: '维护标准资产',
        domain: 'asset',
        description: '创建和编辑标准功能、变体、规则与流程',
      },
      {
        code: 'asset.publish',
        label: '发布标准版本',
        domain: 'asset',
        description: '发布标准功能与模板的不可变版本',
      },
      {
        code: 'asset.delete',
        label: '归档/删除资产',
        domain: 'asset',
        description: '归档或停用公司标准资产',
      },
      {
        code: 'promotion.review',
        label: '查看入库待审',
        domain: 'asset',
        description: '查看和微调项目反哺抽取的入库候选',
      },
      {
        code: 'promotion.approve',
        label: '批准入库待审',
        domain: 'asset',
        description: '批准或驳回资产入库待审写入正式库',
      },
    ],
  },
  {
    domain: 'system',
    label: '系统治理与安全审计',
    permissions: [
      {
        code: 'rbac.manage',
        label: '角色与权限管理',
        domain: 'system',
        description: '管理成员账号、角色权限与多角色分配',
      },
      {
        code: 'ai_hub.manage',
        label: '智能体中心管理',
        domain: 'system',
        description: '配置智能体模型凭据与路由策略',
      },
      {
        code: 'audit.view',
        label: '查看审计日志',
        domain: 'system',
        description: '检索和查看操作与调工时审计记录',
      },
      {
        code: 'system.settings',
        label: '系统基础设置',
        domain: 'system',
        description: '维护租户级系统参数与全局配置',
      },
    ],
  },
]

const PERMISSION_LABEL_MAP = new Map<string, { label: string; domain: string }>(
  CANONICAL_PERMISSION_DOMAINS.flatMap((group) =>
    group.permissions.map((perm) => [
      perm.code,
      { label: perm.label, domain: group.domain },
    ]),
  ),
)

const DOMAIN_LABEL_MAP = new Map<string, string>(
  CANONICAL_PERMISSION_DOMAINS.map((group) => [group.domain, group.label]),
)

type RawPermission = {
  code?: string
  key?: string
  name?: string
  label?: string
  domain?: string
  description?: string
}

type RawDomain = {
  domain?: string
  code?: string
  key?: string
  name?: string
  label?: string
  permissions?: RawPermission[]
  items?: RawPermission[]
}

function normalizePermissionCatalog(raw: unknown): PermissionDomainGroup[] {
  if (!raw || typeof raw !== 'object') {
    return CANONICAL_PERMISSION_DOMAINS
  }

  const obj = raw as {
    domains?: RawDomain[]
    groups?: RawDomain[]
    items?: RawPermission[]
    permissions?: RawPermission[]
  }

  const domainList = Array.isArray(obj.domains)
    ? obj.domains
    : Array.isArray(obj.groups)
      ? obj.groups
      : null

  if (domainList && domainList.length > 0) {
    const parsed: PermissionDomainGroup[] = []
    for (const d of domainList) {
      const domainKey = String(d.domain || d.code || d.key || '').trim()
      const rawPerms = Array.isArray(d.permissions)
        ? d.permissions
        : Array.isArray(d.items)
          ? d.items
          : []
      if (!domainKey || rawPerms.length === 0) continue
      const permissions: PermissionItem[] = rawPerms
        .map((p): PermissionItem | null => {
          const code = String(p.code || p.key || '').trim()
          if (!code) return null
          const fallback = PERMISSION_LABEL_MAP.get(code)
          return {
            code,
            label: String(p.label || p.name || fallback?.label || code),
            domain: domainKey,
            description: p.description ? String(p.description) : undefined,
          }
        })
        .filter((item): item is PermissionItem => item !== null)
      if (permissions.length > 0) {
        parsed.push({
          domain: domainKey,
          label: String(
            d.label || d.name || DOMAIN_LABEL_MAP.get(domainKey) || domainKey,
          ),
          permissions,
        })
      }
    }
    if (parsed.length > 0) return parsed
  }

  const flatList = Array.isArray(raw)
    ? (raw as RawPermission[])
    : Array.isArray(obj.permissions)
      ? obj.permissions
      : Array.isArray(obj.items)
        ? obj.items
        : null

  if (flatList && flatList.length > 0) {
    const grouped = new Map<string, PermissionItem[]>()
    for (const p of flatList) {
      const code = String(p.code || p.key || '').trim()
      if (!code) continue
      const fallback = PERMISSION_LABEL_MAP.get(code)
      const domainKey = String(
        p.domain || fallback?.domain || code.split('.')[0] || 'governance',
      )
      const list = grouped.get(domainKey) ?? []
      list.push({
        code,
        label: String(p.label || p.name || fallback?.label || code),
        domain: domainKey,
        description: p.description ? String(p.description) : undefined,
      })
      grouped.set(domainKey, list)
    }
    const parsed = Array.from(grouped.entries()).map(([domainKey, perms]) => ({
      domain: domainKey,
      label: DOMAIN_LABEL_MAP.get(domainKey) ?? domainKey,
      permissions: perms,
    }))
    if (parsed.length > 0) return parsed
  }

  return CANONICAL_PERMISSION_DOMAINS
}

export async function listRbacPermissions(): Promise<PermissionDomainGroup[]> {
  const data = await governanceRequest<unknown>('/rbac/permissions')
  return normalizePermissionCatalog(data)
}
