import { describe, expect, it } from 'vitest'

import type { Permission } from '@/types/permission'
import { groupPermissions, hasPermission } from '@/utils/permission'

function permission(id: number, code: string, name = code): Permission {
  return {
    id,
    code,
    name,
    description: null,
    created_at: '2026-01-01T00:00:00',
    updated_at: '2026-01-01T00:00:00',
  }
}

describe('hasPermission', () => {
  it('无需权限码时只要求调用方自行保证已登录', () => {
    expect(hasPermission(null)).toBe(true)
    expect(hasPermission(null, [])).toBe(true)
  })

  it('未登录用户不能通过权限检查', () => {
    expect(hasPermission(null, 'user:list')).toBe(false)
  })

  it('超级管理员绕过权限码', () => {
    const subject = { is_superuser: true, permissions: [] }
    expect(hasPermission(subject, 'user:delete')).toBe(true)
    expect(hasPermission(subject, ['user:delete', 'role:delete'])).toBe(true)
  })

  it('普通用户需要拥有全部所需权限', () => {
    const subject = { is_superuser: false, permissions: ['user:list', 'role:list'] }
    expect(hasPermission(subject, 'user:list')).toBe(true)
    expect(hasPermission(subject, ['user:list', 'role:list'])).toBe(true)
    expect(hasPermission(subject, ['user:list', 'user:delete'])).toBe(false)
  })
})

describe('groupPermissions', () => {
  it('按权限码前缀分组并保留未知资源', () => {
    const groups = groupPermissions([
      permission(1, 'user:list'),
      permission(2, 'role:list'),
      permission(3, 'user:create'),
      permission(4, 'report:export'),
    ])

    expect(groups.map((group) => group.label)).toEqual(['用户管理', '角色管理', 'report'])
    expect(groups[0]?.items.map((item) => item.code)).toEqual(['user:list', 'user:create'])
  })
})
