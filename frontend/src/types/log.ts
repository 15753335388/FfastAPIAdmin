import type { PageQuery } from '@/types/api'

export interface OperationLog {
  id: number
  user_id: number | null
  username: string | null
  method: string
  path: string
  action: string
  resource: string
  status_code: number
  success: boolean
  duration_ms: number
  ip: string
  user_agent: string
  request_id: string
  summary: string
  created_at: string
}

export interface OperationLogQuery extends PageQuery {
  keyword?: string
  method?: string
  success?: boolean
  created_from?: string
  created_to?: string
}

export interface LoginLog {
  id: number
  user_id: number | null
  username: string
  success: boolean
  reason: string
  ip: string
  user_agent: string
  request_id: string
  created_at: string
}

export interface LoginLogQuery extends PageQuery {
  keyword?: string
  success?: boolean
  created_from?: string
  created_to?: string
}
