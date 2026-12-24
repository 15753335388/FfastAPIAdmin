import { beforeEach, describe, expect, it } from 'vitest'

import { clearTokens, getAccessToken, getRefreshToken, setTokens } from '@/utils/auth-storage'

describe('auth-storage', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('保存并读取访问/刷新令牌', () => {
    setTokens({ access_token: 'access-1', refresh_token: 'refresh-1' })
    expect(getAccessToken()).toBe('access-1')
    expect(getRefreshToken()).toBe('refresh-1')
  })

  it('清理后不残留令牌', () => {
    setTokens({ access_token: 'access-1', refresh_token: 'refresh-1' })
    clearTokens()
    expect(getAccessToken()).toBeNull()
    expect(getRefreshToken()).toBeNull()
  })
})
