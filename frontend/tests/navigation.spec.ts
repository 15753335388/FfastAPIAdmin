import { describe, expect, it } from 'vitest'

import { safeRedirect } from '@/utils/navigation'

describe('safeRedirect', () => {
  it('允许站内路径并保留查询参数', () => {
    expect(safeRedirect('/users?page=2')).toBe('/users?page=2')
  })

  it('拒绝外部地址和协议相对地址', () => {
    expect(safeRedirect('https://evil.example')).toBe('/dashboard')
    expect(safeRedirect('//evil.example/path')).toBe('/dashboard')
    expect(safeRedirect('/\\evil.example')).toBe('/dashboard')
    expect(safeRedirect(undefined)).toBe('/dashboard')
  })

  it('拒绝跳回登录页，避免登录后循环', () => {
    expect(safeRedirect('/login')).toBe('/dashboard')
    expect(safeRedirect('/login?redirect=/users')).toBe('/dashboard')
  })
})
