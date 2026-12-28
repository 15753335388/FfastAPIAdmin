import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { http } from '@/api/client'
import {
  deleteNotification,
  getUnreadCount,
  listMyNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  sendNotification,
} from '@/api/notifications'
import { getTask, listTasks, retryTask } from '@/api/tasks'

const notification = {
  id: 1,
  title: '系统维护通知',
  content: '今晚维护',
  level: 'warning',
  is_read: false,
  read_at: null,
  sender_id: 1,
  sender_name: 'admin',
  created_at: '2026-12-28T10:00:00',
}

const task = {
  id: 9,
  task_type: 'email.send',
  status: 'success',
  payload: { to: 'a@example.com' },
  attempts: 1,
  max_attempts: 3,
  result: 'ok',
  last_error: null,
  created_by_id: 1,
  created_by_username: 'admin',
  started_at: '2026-12-28T10:00:00',
  finished_at: '2026-12-28T10:00:01',
  created_at: '2026-12-28T10:00:00',
  updated_at: '2026-12-28T10:00:01',
}

describe('notifications api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('获取我的通知列表并透传筛选参数', async () => {
    httpMock.onGet('/notifications').reply(200, {
      code: 0,
      message: 'success',
      data: { items: [notification], total: 1, page: 1, page_size: 20 },
      request_id: null,
    })

    const result = await listMyNotifications({ page: 1, page_size: 20, is_read: false })

    expect(result.total).toBe(1)
    expect(result.items[0].title).toBe('系统维护通知')
    expect(httpMock.history.get[0]?.params).toEqual({ page: 1, page_size: 20, is_read: false })
  })

  it('未读数、标记已读、全部已读与删除请求路径正确', async () => {
    httpMock.onGet('/notifications/unread-count').reply(200, {
      code: 0,
      message: 'success',
      data: { count: 3 },
      request_id: null,
    })
    httpMock.onPost('/notifications/1/read').reply(200, {
      code: 0,
      message: 'updated',
      data: { ...notification, is_read: true, read_at: '2026-12-28T10:05:00' },
      request_id: null,
    })
    httpMock.onPost('/notifications/read-all').reply(200, {
      code: 0,
      message: 'updated',
      data: { updated: 2 },
      request_id: null,
    })
    httpMock.onDelete('/notifications/1').reply(200, {
      code: 0,
      message: 'deleted',
      data: null,
      request_id: null,
    })

    expect(await getUnreadCount()).toEqual({ count: 3 })
    const read = await markNotificationRead(1)
    expect(read.is_read).toBe(true)
    expect(await markAllNotificationsRead()).toEqual({ updated: 2 })
    expect(await deleteNotification(1)).toBeNull()
    expect(httpMock.history.delete[0]?.url).toBe('/notifications/1')
  })

  it('发送通知提交标题、内容、目标与邮件开关', async () => {
    httpMock.onPost('/notifications/send').reply(200, {
      code: 0,
      message: 'success',
      data: { notification_count: 2, email_task_count: 1 },
      request_id: null,
    })

    const payload = {
      title: '通知',
      content: '内容',
      level: 'info' as const,
      target_type: 'users' as const,
      user_ids: [2, 3],
      also_email: true,
    }
    const result = await sendNotification(payload)

    expect(result).toEqual({ notification_count: 2, email_task_count: 1 })
    const request = httpMock.history.post[0]
    expect(request?.url).toBe('/notifications/send')
    expect(JSON.parse(request?.data as string)).toEqual(payload)
  })

  it('发送通知无权限时归一化为 ApiError', async () => {
    httpMock.onPost('/notifications/send').reply(403, {
      code: 40300,
      message: '没有执行该操作的权限',
      data: null,
      request_id: null,
    })

    await expect(
      sendNotification({ title: 't', content: 'c', target_type: 'all' }),
    ).rejects.toMatchObject({ name: 'ApiError', status: 403, code: 40300 })
  })
})

describe('tasks api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('查询任务列表并透传筛选参数', async () => {
    httpMock.onGet('/tasks').reply(200, {
      code: 0,
      message: 'success',
      data: { items: [task], total: 1, page: 1, page_size: 20 },
      request_id: null,
    })

    const result = await listTasks({ page: 1, page_size: 20, status: 'failed', keyword: 'mail' })

    expect(result.items[0].payload).toEqual({ to: 'a@example.com' })
    expect(httpMock.history.get[0]?.params).toEqual({
      page: 1,
      page_size: 20,
      status: 'failed',
      keyword: 'mail',
    })
  })

  it('获取任务详情与重试任务', async () => {
    httpMock.onGet('/tasks/9').reply(200, {
      code: 0,
      message: 'success',
      data: task,
      request_id: null,
    })
    httpMock.onPost('/tasks/9/retry').reply(200, {
      code: 0,
      message: '任务已重新提交',
      data: { ...task, status: 'pending', attempts: 0 },
      request_id: null,
    })

    expect((await getTask(9)).id).toBe(9)
    const retried = await retryTask(9)
    expect(retried.status).toBe('pending')
    expect(httpMock.history.post[0]?.url).toBe('/tasks/9/retry')
  })

  it('任务不存在时抛出 ApiError', async () => {
    httpMock.onGet('/tasks/404').reply(404, {
      code: 40400,
      message: '任务不存在',
      data: null,
      request_id: null,
    })

    await expect(getTask(404)).rejects.toMatchObject({
      name: 'ApiError',
      status: 404,
      message: '任务不存在',
    })
  })
})
