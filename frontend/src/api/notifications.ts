import { request } from '@/api/client'
import type { PageResult } from '@/types/api'
import type {
  NotificationItem,
  NotificationQuery,
  NotificationSendPayload,
  NotificationSendResult,
} from '@/types/notification'

export function listMyNotifications(
  params: NotificationQuery,
): Promise<PageResult<NotificationItem>> {
  return request<PageResult<NotificationItem>>({
    url: '/notifications',
    method: 'get',
    params,
  })
}

export function getUnreadCount(): Promise<{ count: number }> {
  return request<{ count: number }>({ url: '/notifications/unread-count', method: 'get' })
}

export function markNotificationRead(id: number): Promise<NotificationItem> {
  return request<NotificationItem>({ url: `/notifications/${id}/read`, method: 'post' })
}

export function markAllNotificationsRead(): Promise<{ updated: number }> {
  return request<{ updated: number }>({ url: '/notifications/read-all', method: 'post' })
}

export function deleteNotification(id: number): Promise<null> {
  return request<null>({ url: `/notifications/${id}`, method: 'delete' })
}

export function sendNotification(
  payload: NotificationSendPayload,
): Promise<NotificationSendResult> {
  return request<NotificationSendResult>({
    url: '/notifications/send',
    method: 'post',
    data: payload,
  })
}
