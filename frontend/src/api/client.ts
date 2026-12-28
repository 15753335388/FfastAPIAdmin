import axios, {
  type AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from 'axios'

import type { ApiResponse } from '@/types/api'
import type { TokenResponse } from '@/types/auth'
import { clearTokens, getAccessToken, getRefreshToken, setTokens } from '@/utils/auth-storage'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api/v1'

export class ApiError extends Error {
  readonly status?: number
  readonly code?: number
  readonly fieldErrors: string[]
  readonly data?: unknown

  constructor(
    message: string,
    status?: number,
    code?: number,
    fieldErrors: string[] = [],
    data?: unknown,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fieldErrors = fieldErrors
    this.data = data
  }
}

interface ValidationDetail {
  field?: string
  message?: string
  type?: string
}

interface ErrorData {
  errors?: ValidationDetail[]
  detail?: string
}

interface RetryableConfig extends InternalAxiosRequestConfig {
  _retry?: boolean
}

// 导出实例便于单元测试和特殊场景复用；业务代码应优先调用 request()
export const http = axios.create({ baseURL: BASE_URL, timeout: 15000 })
// 刷新请求使用独立实例，避免被同一响应拦截器再次捕获造成递归刷新
export const refreshClient = axios.create({ baseURL: BASE_URL, timeout: 15000 })

function normalizeAxiosError(error: unknown): ApiError {
  if (error instanceof ApiError) return error

  if (axios.isAxiosError(error)) {
    const axiosError = error as AxiosError<ApiResponse<ErrorData | null>>
    const status = axiosError.response?.status
    const body = axiosError.response?.data
    const details = body?.data && typeof body.data === 'object' ? body.data.errors : undefined
    const fieldErrors = Array.isArray(details)
      ? details.map((item) => item.message).filter((item): item is string => Boolean(item))
      : []

    let message = body?.message
    if (status === 422 && fieldErrors.length > 0) {
      message = fieldErrors[0]
    }
    if (!message) {
      if (axiosError.code === 'ECONNABORTED' || axiosError.code === 'ETIMEDOUT') {
        message = '请求超时，请稍后重试'
      } else if (!axiosError.response) {
        message = '无法连接服务器，请检查后端服务是否启动'
      } else if (status === 413) {
        message = '文件超过服务器允许大小'
      } else {
        message = `请求失败（${status ?? '未知状态'}）`
      }
    }

    return new ApiError(message, status, body?.code, fieldErrors, body?.data)
  }

  if (error instanceof Error) return new ApiError(error.message)
  return new ApiError('操作失败，请稍后重试')
}

let redirecting = false

function redirectToLogin(): void {
  clearTokens()
  if (typeof window === 'undefined' || redirecting) return
  if (window.location.pathname.startsWith('/login')) return

  redirecting = true
  const current = `${window.location.pathname}${window.location.search}`
  window.location.assign(`/login?redirect=${encodeURIComponent(current)}`)
}

let refreshPromise: Promise<TokenResponse> | null = null

async function performRefresh(): Promise<TokenResponse> {
  const refreshToken = getRefreshToken()
  if (!refreshToken) {
    throw new ApiError('登录已过期，请重新登录', 401)
  }

  try {
    const { data: body } = await refreshClient.post<ApiResponse<TokenResponse>>('/auth/refresh', {
      refresh_token: refreshToken,
    })
    if (body.code !== 0 || !body.data) {
      throw new ApiError(body.message || '登录已过期，请重新登录', 401, body.code)
    }
    setTokens(body.data)
    return body.data
  } catch (error) {
    throw normalizeAxiosError(error)
  }
}

/** 并发多个请求同时 401 时共用一次刷新，避免 refresh token 被并发使用。 */
function refreshSession(): Promise<TokenResponse> {
  if (!refreshPromise) {
    refreshPromise = performRefresh().finally(() => {
      refreshPromise = null
    })
  }
  return refreshPromise
}

http.interceptors.request.use((config) => {
  const token = getAccessToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

http.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (!axios.isAxiosError(error)) {
      throw normalizeAxiosError(error)
    }

    // 下载接口使用 responseType=blob，错误信封也会是 Blob，先还原成 JSON 再归一化
    if (error.response?.data instanceof Blob) {
      try {
        const text = await error.response.data.text()
        error.response.data = JSON.parse(text)
      } catch {
        // 非 JSON 内容（如网关 HTML 错误页）保留原样，由后续逻辑给出通用提示
      }
    }

    const original = error.config as RetryableConfig | undefined
    const status = error.response?.status
    const url = original?.url ?? ''
    const isAuthEndpoint = url.includes('/auth/login') || url.includes('/auth/refresh')

    if (status === 401 && original && !isAuthEndpoint) {
      if (original._retry) {
        redirectToLogin()
        throw new ApiError('登录已过期，请重新登录', 401)
      }
      if (!getRefreshToken()) {
        redirectToLogin()
        throw new ApiError('登录已过期，请重新登录', 401)
      }

      original._retry = true
      try {
        await refreshSession()
      } catch {
        redirectToLogin()
        throw new ApiError('登录已过期，请重新登录', 401)
      }

      // 刷新成功后再重试一次原请求；重试失败按正常错误返回，不改写为“登录过期”
      return http.request(original)
    }

    throw normalizeAxiosError(error)
  },
)

/** 发送请求并解包统一信封，业务成功时只返回 data。 */
export async function request<T>(config: AxiosRequestConfig): Promise<T> {
  try {
    const response = await http.request<ApiResponse<T>>(config)
    const body = response.data
    if (body.code !== 0) {
      throw new ApiError(body.message || '请求失败', response.status, body.code, [], body.data)
    }
    return body.data
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw normalizeAxiosError(error)
  }
}

export function getErrorMessage(error: unknown, fallback = '操作失败，请稍后重试'): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error && error.message) return error.message
  return fallback
}
