const SIZE_UNITS = ['B', 'KB', 'MB', 'GB', 'TB']

/** 将字节数格式化为带单位的可读文本。 */
export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B'
  if (bytes < 1024) return `${Math.round(bytes)} B`

  let value = bytes
  let unitIndex = 0
  while (value >= 1024 && unitIndex < SIZE_UNITS.length - 1) {
    value /= 1024
    unitIndex += 1
  }
  return `${value.toFixed(1)} ${SIZE_UNITS[unitIndex]}`
}

function decodeFilename(value: string): string {
  let decoded = value
  try {
    decoded = decodeURIComponent(value)
  } catch {
    // 非法编码时保留原始文本，避免下载流程直接失败
  }
  // 只保留最后一段文件名，去除路径分隔符、控制字符与首尾空白
  const basename = decoded.replace(/\\/g, '/').split('/').pop() ?? ''
  return basename.replace(/[\u0000-\u001f\u007f]/g, '').trim()
}

/**
 * 从 Content-Disposition 中解析文件名：优先 RFC 5987 的 filename*，
 * 其次兼容普通 filename="..."。
 */
export function parseContentDisposition(header?: string | null): string | null {
  if (!header) return null

  const extended = /filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)/i.exec(header)
  if (extended?.[1]) {
    const name = decodeFilename(extended[1])
    if (name) return name
  }

  const plain = /filename\s*=\s*"?([^";]+)"?/i.exec(header)
  if (plain?.[1]) {
    const name = decodeFilename(plain[1])
    if (name) return name
  }
  return null
}

/** 通过临时 <a> 触发浏览器保存 Blob 内容，并及时释放对象 URL。 */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}
