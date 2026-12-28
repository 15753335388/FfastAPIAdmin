import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { http } from '@/api/client'
import { sendEmail } from '@/api/emails'

describe('emails api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('发送邮件时提交多个收件人、主题与正文', async () => {
    httpMock.onPost('/emails/send').reply(200, {
      code: 0,
      message: 'success',
      data: { task_count: 2 },
      request_id: null,
    })

    const payload = {
      to: ['a@example.com', 'b@example.com'],
      subject: '通知',
      content: '正文',
    }
    const result = await sendEmail(payload)

    expect(result).toEqual({ task_count: 2 })
    const request = httpMock.history.post[0]
    expect(request?.url).toBe('/emails/send')
    expect(JSON.parse(request?.data as string)).toEqual(payload)
  })

  it('无权限时归一化为 ApiError', async () => {
    httpMock.onPost('/emails/send').reply(403, {
      code: 40300,
      message: '没有执行该操作的权限',
      data: null,
      request_id: null,
    })

    await expect(
      sendEmail({ to: ['a@example.com'], subject: '主题', content: '正文' }),
    ).rejects.toMatchObject({ name: 'ApiError', status: 403, code: 40300 })
  })
})
