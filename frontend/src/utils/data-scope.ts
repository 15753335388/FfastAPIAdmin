import type { RoleDataScope } from '@/types/role'

export const DATA_SCOPE_OPTIONS: { label: string; value: RoleDataScope }[] = [
  { label: '全部数据', value: 'all' },
  { label: '本部门数据', value: 'dept' },
  { label: '本部门及下级数据', value: 'dept_and_children' },
  { label: '仅本人数据', value: 'self' },
]

const SCOPE_LABELS: Record<RoleDataScope, string> = {
  all: '全部数据',
  dept: '本部门数据',
  dept_and_children: '本部门及下级数据',
  self: '仅本人数据',
}

export function dataScopeLabel(value: string): string {
  return SCOPE_LABELS[value as RoleDataScope] ?? value
}
