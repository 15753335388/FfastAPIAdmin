import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { ApiError, http } from '@/api/client'
import { downloadFile, uploadFile } from '@/api/files'

const fileItem = {
  id: 1,
  original_name: 'hello.txt',
  content_type: 'text/plain',
  size: 5,
  sha256: 'a'.repeat(64),
  uploader_id: 1,
  biz_type: 'general',
  previewable: false,
  created_at: '2026-01-01T00:00:00',
  updated_at: '2026-01-01T00:00:00',
}

describe('files api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('上传时使用 FormData 并传递业务类型', async () => {
    httpMock.onPost('/files/upload').reply(201, {
      code: 0,
      message: 'created',
      data: fileItem,
      request_id: null,
    })

    const file = new File(['hello'], 'hello.txt', { type: 'text/plain' })
    const result = await uploadFile(file, { bizType: 'avatar' })

    expect(result.id).toBe(1)
    const request = httpMock.history.post[0]
    expect(request?.data).toBeInstanceOf(FormData)
    const form = request?.data as FormData
    expect(form.get('biz_type')).toBe('avatar')
    expect(form.get('file')).toBeInstanceOf(File)
    expect(request?.timeout).toBe(0)
  })

  it('下载时返回 Blob 并解析 Content-Disposition 文件名', async () => {
    const blob = new Blob(['hello'], { type: 'text/plain' })
    httpMock.onGet('/files/1/download').reply(200, blob, {
      'content-disposition':
        'attachment; filename="fallback.txt"; filename*=UTF-8\'\'%E6%B5%8B%E8%AF%95.txt',
      'content-type': 'text/plain',
    })

    const result = await downloadFile(1, 'fallback.txt')

    expect(result.filename).toBe('测试.txt')
    expect(result.blob).toBeInstanceOf(Blob)
  })

  it('下载接口的 JSON 错误 Blob 会还原为 ApiError', async () => {
    const errorBlob = new Blob(
      [
        JSON.stringify({
          code: 40300,
          message: '没有执行该操作的权限',
          data: null,
          request_id: null,
        }),
      ],
      { type: 'application/json' },
    )
    httpMock.onGet('/files/2/download').reply(403, errorBlob)

    await expect(downloadFile(2)).rejects.toMatchObject({
      name: 'ApiError',
      message: '没有执行该操作的权限',
      status: 403,
      code: 40300,
    })
    await expect(downloadFile(2)).rejects.toBeInstanceOf(ApiError)
  })
})
