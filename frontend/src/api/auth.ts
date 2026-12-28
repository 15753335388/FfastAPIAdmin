import { request } from '@/api/client'
import type {
  CaptchaResponse,
  ChangePasswordPayload,
  LoginPayload,
  TokenResponse,
} from '@/types/auth'
import type { User } from '@/types/user'

export function login(payload: LoginPayload): Promise<TokenResponse> {
  return request<TokenResponse>({ url: '/auth/login', method: 'post', data: payload })
}

export function getCaptcha(): Promise<CaptchaResponse> {
  return request<CaptchaResponse>({ url: '/auth/captcha', method: 'get' })
}

export function getCurrentUser(): Promise<User> {
  return request<User>({ url: '/auth/me', method: 'get' })
}

export function changePassword(payload: ChangePasswordPayload): Promise<TokenResponse> {
  return request<TokenResponse>({ url: '/auth/change-password', method: 'post', data: payload })
}

export function logout(refreshToken?: string | null): Promise<null> {
  return request<null>({
    url: '/auth/logout',
    method: 'post',
    data: refreshToken ? { refresh_token: refreshToken } : {},
  })
}
