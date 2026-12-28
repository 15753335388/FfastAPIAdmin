import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { changePassword, getCaptcha, login, logout } from '@/api/auth'
import { ApiError, http } from '@/api/client'
import { forceLogoutUser } from '@/api/users'
import { validatePasswordStrength } from '@/utils/password'

const tokenBody = {
  access_token: 'access',
  refresh_token: 'refresh',
  token_type: 'bearer',
  expires_in: 1800,
  must_change_password: true,
}

describe('auth api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('获取验证码', async () => {
    httpMock.onGet('/auth/captcha').reply(200, {
      code: 0,
      message: 'success',
      data: { captcha_id: 'abc', image: 'data:image/svg+xml;base64,xxx', expires_in: 300 },
      request_id: null,
    })

    const data = await getCaptcha()
    expect(data.captcha_id).toBe('abc')
    expect(data.expires_in).toBe(300)
  })

  it('修改密码并返回带 must_change_password 的新令牌', async () => {
    httpMock.onPost('/auth/change-password').reply(200, {
      code: 0,
      message: '密码已修改',
      data: { ...tokenBody, must_change_password: false },
      request_id: null,
    })

    const data = await changePassword({
      old_password: 'Password123!',
      new_password: 'ChangedPass789!',
    })
    expect(data.must_change_password).toBe(false)
    expect(httpMock.history.post[0]?.data).toBe(
      JSON.stringify({ old_password: 'Password123!', new_password: 'ChangedPass789!' }),
    )
  })

  it('退出登录携带 refresh token', async () => {
    httpMock.onPost('/auth/logout').reply(200, {
      code: 0,
      message: '已退出登录',
      data: null,
      request_id: null,
    })

    await logout('refresh-token')
    expect(httpMock.history.post[0]?.data).toBe(JSON.stringify({ refresh_token: 'refresh-token' }))
  })

  it('强制下线接口', async () => {
    httpMock.onPost('/users/3/force-logout').reply(200, {
      code: 0,
      message: '用户已强制下线',
      data: null,
      request_id: null,
    })

    await forceLogoutUser(3)
    expect(httpMock.history.post[0]?.url).toBe('/users/3/force-logout')
  })

  it('错误响应中的 data 透传到 ApiError', async () => {
    httpMock.onPost('/auth/login').reply(400, {
      code: 40001,
      message: '请输入验证码',
      data: { captcha_required: true },
      request_id: null,
    })

    await expect(login({ username: 'admin', password: 'Password123!' })).rejects.toMatchObject({
      name: 'ApiError',
      code: 40001,
      data: { captcha_required: true },
    })
    await expect(login({ username: 'admin', password: 'Password123!' })).rejects.toBeInstanceOf(
      ApiError,
    )
  })
})

describe('validatePasswordStrength', () => {
  it('校验长度、空白与字符类别', () => {
    expect(validatePasswordStrength('Password123!')).toBeNull()
    expect(validatePasswordStrength('short1!')).toContain('8-128')
    expect(validatePasswordStrength('Password 123')).toContain('空白')
    expect(validatePasswordStrength('alllowercase')).toContain('至少三种')
    expect(validatePasswordStrength('Abcdefgh123')).toBeNull()
  })
})
