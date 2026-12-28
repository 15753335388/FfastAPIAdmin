import { describe, expect, it } from 'vitest'

import type { Permission } from '@/types/permission'
import { formatFileSize, parseContentDisposition } from '@/utils/file'
import { groupPermissions } from '@/utils/permission'

describe('formatFileSize', () => {
  it('按单位格式化字节数', () => {
    expect(formatFileSize(0)).toBe('0 B')
    expect(formatFileSize(-1)).toBe('0 B')
    expect(formatFileSize(512)).toBe('512 B')
    expect(formatFileSize(1536)).toBe('1.5 KB')
    expect(formatFileSize(1024 * 1024)).toBe('1.0 MB')
    expect(formatFileSize(1024 * 1024 * 1024)).toBe('1.0 GB')
  })
})

describe('parseContentDisposition', () => {
  it('优先解析 RFC 5987 的 filename*', () => {
    const header = 'attachment; filename="fallback.txt"; filename*=UTF-8\'\'%E6%B5%8B%E8%AF%95.txt'
    expect(parseContentDisposition(header)).toBe('测试.txt')
  })

  it('兼容普通 filename 与内联类型', () => {
    expect(parseContentDisposition('inline; filename="report.pdf"')).toBe('report.pdf')
    expect(parseContentDisposition('attachment; filename=plain.txt')).toBe('plain.txt')
  })

  it('缺少文件名或编码非法时安全回退', () => {
    expect(parseContentDisposition(undefined)).toBeNull()
    expect(parseContentDisposition('attachment')).toBeNull()
    expect(parseContentDisposition("attachment; filename*=UTF-8''%E0%A4%A")).toBe('%E0%A4%A')
  })

  it('去除路径分隔符与控制字符', () => {
    expect(parseContentDisposition('attachment; filename="../../evil.txt"')).toBe('evil.txt')
  })
})

describe('groupPermissions 文件资源', () => {
  it('文件权限归入文件管理分组', () => {
    const permission: Permission = {
      id: 1,
      code: 'file:upload',
      name: '上传文件',
      description: null,
      created_at: '2026-01-01T00:00:00',
      updated_at: '2026-01-01T00:00:00',
    }
    const groups = groupPermissions([permission])
    expect(groups[0]?.resource).toBe('file')
    expect(groups[0]?.label).toBe('文件管理')
  })
})
