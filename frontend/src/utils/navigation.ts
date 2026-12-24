const LOGIN_PATH = '/login'

/**
 * 仅接受站内绝对路径，避免开放重定向（如 //evil.com、https://evil.com、/\evil.com）。
 * 同时禁止跳回登录页，防止登录成功后出现循环跳转。
 */
export function safeRedirect(value: unknown, fallback = '/dashboard'): string {
  if (typeof value !== 'string') return fallback
  const target = value.trim()
  if (!target.startsWith('/') || target.startsWith('//') || target.includes('\\')) {
    return fallback
  }
  if (
    target === LOGIN_PATH ||
    target.startsWith(`${LOGIN_PATH}?`) ||
    target.startsWith(`${LOGIN_PATH}#`)
  ) {
    return fallback
  }
  return target
}
