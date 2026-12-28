import { request } from '@/api/client'
import type { PageResult } from '@/types/api'
import type { TaskItem, TaskQuery } from '@/types/task'

export function listTasks(params: TaskQuery): Promise<PageResult<TaskItem>> {
  return request<PageResult<TaskItem>>({ url: '/tasks', method: 'get', params })
}

export function getTask(id: number): Promise<TaskItem> {
  return request<TaskItem>({ url: `/tasks/${id}`, method: 'get' })
}

export function retryTask(id: number): Promise<TaskItem> {
  return request<TaskItem>({ url: `/tasks/${id}/retry`, method: 'post' })
}
