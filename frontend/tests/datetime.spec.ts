import dayjs from 'dayjs'
import utc from 'dayjs/plugin/utc'
import { describe, expect, it } from 'vitest'

import { formatDateTime, normalizeUtc } from '@/utils/datetime'

dayjs.extend(utc)

describe('normalizeUtc', () => {
  it('为不带时区的后端时间补上 UTC 标记', () => {
    expect(normalizeUtc('2026-01-02T03:04:05')).toBe('2026-01-02T03:04:05Z')
  })

  it('保留已有的时区信息', () => {
    expect(normalizeUtc('2026-01-02T03:04:05Z')).toBe('2026-01-02T03:04:05Z')
    expect(normalizeUtc('2026-01-02T03:04:05+08:00')).toBe('2026-01-02T03:04:05+08:00')
  })
})

describe('formatDateTime', () => {
  it('把无时区时间按 UTC 解析后转换为本地时间展示', () => {
    const expected = dayjs.utc('2026-01-02T03:04:05Z').local().format('YYYY-MM-DD HH:mm:ss')
    expect(formatDateTime('2026-01-02T03:04:05')).toBe(expected)
  })

  it('空值或非法时间返回占位符', () => {
    expect(formatDateTime(null)).toBe('-')
    expect(formatDateTime('not-a-date')).toBe('-')
  })
})
