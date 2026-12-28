import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { ApiError, http, refreshClient, request } from '@/api/client'
import { clearTokens, getAccessToken, setTokens } from '@/utils/auth-storage'

const tokenBody = {
  code: 0,
  message: 'success',
  data: {
    access_token: 'new-access',
    refresh_token: 'new-refresh',
    token_type: 'bearer',
    expires_in: 1800,
    must_change_password: false,
  },
  request_id: null,
}

describe('api client 401 refresh', () => {
  let httpMock: MockAdapter
  let refreshMock: MockAdapter

  beforeEach(() => {
    window.localStorage.clear()
    window.history.pushState({}, '', '/')
    httpMock = new MockAdapter(http)
    refreshMock = new MockAdapter(refreshClient)
  })

  afterEach(() => {
    httpMock.restore()
    refreshMock.restore()
    clearTokens()
    window.history.pushState({}, '', '/')
  })

  it('刷新成功后更新令牌并重试原请求一次', async () => {
    setTokens({ access_token: 'expired-access', refresh_token: 'old-refresh' })
    httpMock
      .onGet('/protected')
      .replyOnce(401, { code: 40102, message: 'expired', data: null, request_id: null })
      .onGet('/protected')
      .reply(200, { code: 0, message: 'success', data: { ok: true }, request_id: null })
    refreshMock.onPost('/auth/refresh').reply(200, tokenBody)

    const data = await request<{ ok: boolean }>({ url: '/protected', method: 'get' })

    expect(data).toEqual({ ok: true })
    expect(getAccessToken()).toBe('new-access')
    expect(refreshMock.history.post).toHaveLength(1)
    expect(httpMock.history.get).toHaveLength(2)
    expect(httpMock.history.get[1]?.headers?.Authorization).toBe('Bearer new-access')
  })

  it('刷新失败时清空会话并以 401 结束请求', async () => {
    // 将页面置于登录页，使会话过期处理只清理令牌而不触发真实页面跳转
    window.history.pushState({}, '', '/login')
    setTokens({ access_token: 'expired-access', refresh_token: 'old-refresh' })
    httpMock
      .onGet('/protected')
      .reply(401, { code: 40102, message: 'expired', data: null, request_id: null })
    refreshMock
      .onPost('/auth/refresh')
      .reply(401, { code: 40102, message: 'expired', data: null, request_id: null })

    await expect(request({ url: '/protected', method: 'get' })).rejects.toMatchObject({
      name: 'ApiError',
      status: 401,
    })
    expect(getAccessToken()).toBeNull()
  })

  it('将 422 字段错误转换为可展示的业务错误', async () => {
    httpMock.onPost('/invalid').reply(422, {
      code: 42200,
      message: '请求参数校验失败',
      data: {
        errors: [
          { field: 'body.username', message: '用户名格式不正确', type: 'string_pattern_mismatch' },
        ],
      },
      request_id: null,
    })

    await expect(request({ url: '/invalid', method: 'post', data: {} })).rejects.toEqual(
      expect.objectContaining({
        name: 'ApiError',
        message: '用户名格式不正确',
        status: 422,
      }),
    )
    await expect(request({ url: '/invalid', method: 'post', data: {} })).rejects.toBeInstanceOf(
      ApiError,
    )
  })
})
