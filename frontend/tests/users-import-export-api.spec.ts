import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { ApiError, http } from '@/api/client'
import { downloadUserImportTemplate, exportUsers, importUsers } from '@/api/users'

describe('users import/export api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('导出用户时透传筛选参数并解析文件名', async () => {
    const blob = new Blob(['xlsx'], {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    httpMock.onGet('/users/export').reply(200, blob, {
      'content-disposition':
        'attachment; filename="users.xlsx"; filename*=UTF-8\'\'users-20261228010101.xlsx',
    })

    const result = await exportUsers({ keyword: 'alice', is_active: true })

    expect(result.blob).toBeInstanceOf(Blob)
    expect(result.filename).toBe('users-20261228010101.xlsx')
    const request = httpMock.history.get[0]
    expect(request?.params).toEqual({ keyword: 'alice', is_active: true })
    expect(request?.responseType).toBe('blob')
  })

  it('导出接口的 JSON 错误 Blob 会还原为 ApiError', async () => {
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
    httpMock.onGet('/users/export').reply(403, errorBlob)

    await expect(exportUsers({})).rejects.toMatchObject({
      name: 'ApiError',
      message: '没有执行该操作的权限',
      status: 403,
      code: 40300,
    })
    await expect(exportUsers({})).rejects.toBeInstanceOf(ApiError)
  })

  it('下载导入模板时返回 Blob 并解析 Content-Disposition 文件名', async () => {
    const blob = new Blob(['xlsx'])
    httpMock.onGet('/users/import-template').reply(200, blob, {
      'content-disposition': 'attachment; filename="user-import-template.xlsx"',
    })

    const result = await downloadUserImportTemplate()

    expect(result.filename).toBe('user-import-template.xlsx')
    expect(result.blob).toBeInstanceOf(Blob)
  })

  it('导入用户时以 FormData 上传文件并返回导入结果', async () => {
    const resultData = { total_rows: 1, created: 1, errors: [] }
    httpMock.onPost('/users/import').reply(200, {
      code: 0,
      message: '导入成功',
      data: resultData,
      request_id: null,
    })

    const file = new File(['xlsx'], 'users.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    const result = await importUsers(file)

    expect(result).toEqual(resultData)
    const request = httpMock.history.post[0]
    expect(request?.data).toBeInstanceOf(FormData)
    expect((request?.data as FormData).get('file')).toBeInstanceOf(File)
    expect(request?.timeout).toBe(0)
  })

  it('导入校验失败时透传 row_errors 列表', async () => {
    const data = {
      total_rows: 1,
      created: 0,
      row_errors: [{ row: 2, field: '用户名', message: '用户名已存在' }],
    }
    httpMock.onPost('/users/import').reply(422, {
      code: 42200,
      message: '导入数据存在错误，未导入任何数据',
      data,
      request_id: null,
    })

    const file = new File(['xlsx'], 'users.xlsx')
    await expect(importUsers(file)).rejects.toMatchObject({
      name: 'ApiError',
      status: 422,
      code: 42200,
      message: '导入数据存在错误，未导入任何数据',
      data,
    })
  })
})
