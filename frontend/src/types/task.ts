import type { PageQuery } from '@/types/api'

export type TaskStatus = 'pending' | 'running' | 'success' | 'failed'

export interface TaskItem {
  id: number
  task_type: string
  status: TaskStatus
  payload: Record<string, unknown>
  attempts: number
  max_attempts: number
  result: string | null
  last_error: string | null
  created_by_id: number | null
  created_by_username: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
  updated_at: string
}

export interface TaskQuery extends PageQuery {
  status?: TaskStatus
  task_type?: string
  keyword?: string
  created_from?: string
  created_to?: string
}
