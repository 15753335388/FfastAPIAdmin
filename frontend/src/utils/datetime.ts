import dayjs from 'dayjs'
import utc from 'dayjs/plugin/utc'

dayjs.extend(utc)

const HAS_TIMEZONE = /(?:Z|[+-]\d{2}:?\d{2})$/i

/**
 * 后端 DATETIME 字段统一返回不带时区的 UTC ISO 字符串。
 * 若缺少时区标记则补上 Z，避免浏览器按本地时间解析。
 */
export function normalizeUtc(value: string): string {
  const trimmed = value.trim()
  if (!trimmed) return ''
  return HAS_TIMEZONE.test(trimmed) ? trimmed : `${trimmed}Z`
}

export function formatDateTime(
  value: string | null | undefined,
  pattern = 'YYYY-MM-DD HH:mm:ss',
): string {
  if (!value) return '-'
  const date = dayjs.utc(normalizeUtc(value)).local()
  return date.isValid() ? date.format(pattern) : '-'
}
