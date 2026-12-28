import type { PageQuery } from '@/types/api'

export type NotificationLevel = 'info' | 'success' | 'warning' | 'error'

export interface NotificationItem {
  id: number
  title: string
  content: string
  level: NotificationLevel
  is_read: boolean
  read_at: string | null
  sender_id: number | null
  sender_name: string | null
  created_at: string
}

export interface NotificationQuery extends PageQuery {
  is_read?: boolean
}

export interface NotificationSendPayload {
  title: string
  content: string
  level?: NotificationLevel
  target_type: 'all' | 'users'
  user_ids?: number[]
  also_email?: boolean
}

export interface NotificationSendResult {
  notification_count: number
  email_task_count: number
}
