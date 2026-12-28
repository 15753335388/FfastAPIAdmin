import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { http } from '@/api/client'
import { listLoginLogs, listOperationLogs } from '@/api/logs'

const emptyPage = { items: [], total: 0, page: 1, page_size: 20 }

describe('logs api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('查询操作日志时传递筛选参数', async () => {
    httpMock.onGet('/logs/operations').reply(200, {
      code: 0,
      message: 'success',
      data: emptyPage,
      request_id: null,
    })

    const page = await listOperationLogs({
      page: 2,
      page_size: 50,
      keyword: '用户',
      method: 'POST',
      success: false,
    })

    expect(page.total).toBe(0)
    expect(httpMock.history.get[0]?.params).toEqual({
      page: 2,
      page_size: 50,
      keyword: '用户',
      method: 'POST',
      success: false,
    })
  })

  it('查询登录日志时传递关键字与结果筛选', async () => {
    httpMock.onGet('/logs/logins').reply(200, {
      code: 0,
      message: 'success',
      data: emptyPage,
      request_id: null,
    })

    await listLoginLogs({ page: 1, page_size: 20, keyword: 'alice', success: true })

    expect(httpMock.history.get[0]?.params).toEqual({
      page: 1,
      page_size: 20,
      keyword: 'alice',
      success: true,
    })
  })
})
