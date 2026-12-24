const ACCESS_TOKEN_KEY = 'fastapi_admin_access_token'
const REFRESH_TOKEN_KEY = 'fastapi_admin_refresh_token'

function read(key: string): string | null {
  if (typeof window === 'undefined') return null
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

function write(key: string, value: string): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(key, value)
  } catch {
    // 浏览器禁用本地存储或空间不足时忽略写入，用户仍可在当前页面使用内存态会话
  }
}

function remove(key: string): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.removeItem(key)
  } catch {
    // 忽略存储不可用
  }
}

export function getAccessToken(): string | null {
  return read(ACCESS_TOKEN_KEY)
}

export function getRefreshToken(): string | null {
  return read(REFRESH_TOKEN_KEY)
}

export function setTokens(tokens: { access_token: string; refresh_token: string }): void {
  write(ACCESS_TOKEN_KEY, tokens.access_token)
  write(REFRESH_TOKEN_KEY, tokens.refresh_token)
}

export function clearTokens(): void {
  remove(ACCESS_TOKEN_KEY)
  remove(REFRESH_TOKEN_KEY)
}
