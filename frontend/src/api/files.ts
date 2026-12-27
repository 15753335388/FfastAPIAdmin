import { http, request } from '@/api/client'
import type { PageResult } from '@/types/api'
import type { FileItem, FileQuery, UploadFileOptions, UploadOptions } from '@/types/file'
import { parseContentDisposition } from '@/utils/file'

export function listFiles(params: FileQuery): Promise<PageResult<FileItem>> {
  return request<PageResult<FileItem>>({ url: '/files', method: 'get', params })
}

export function getUploadOptions(): Promise<UploadOptions> {
  return request<UploadOptions>({ url: '/files/upload-options', method: 'get' })
}

/** 上传文件；不手动设置 Content-Type，交给浏览器生成 multipart boundary。 */
export function uploadFile(file: File, options: UploadFileOptions = {}): Promise<FileItem> {
  const form = new FormData()
  form.append('file', file)
  if (options.bizType) form.append('biz_type', options.bizType)

  return request<FileItem>({
    url: '/files/upload',
    method: 'post',
    data: form,
    timeout: 0,
    onUploadProgress: (event) => {
      if (options.onProgress && event.total) {
        options.onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)))
      }
    },
  })
}

/** 下载或获取预览内容；错误响应若是 JSON Blob，会由 client 拦截器还原为 ApiError。 */
export async function downloadFile(
  id: number,
  fallbackName = 'download',
  inline = false,
): Promise<{ blob: Blob; filename: string }> {
  const response = await http.get<Blob>(`/files/${id}/download`, {
    params: inline ? { inline: true } : undefined,
    responseType: 'blob',
    timeout: 0,
  })
  const filename =
    parseContentDisposition(response.headers['content-disposition'] as string | undefined) ??
    fallbackName
  return { blob: response.data, filename }
}

export function deleteFile(id: number): Promise<null> {
  return request<null>({ url: `/files/${id}`, method: 'delete' })
}
