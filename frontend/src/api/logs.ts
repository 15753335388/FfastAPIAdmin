import { request } from '@/api/client'
import type { PageResult } from '@/types/api'
import type { LoginLog, LoginLogQuery, OperationLog, OperationLogQuery } from '@/types/log'

export function listOperationLogs(params: OperationLogQuery): Promise<PageResult<OperationLog>> {
  return request<PageResult<OperationLog>>({ url: '/logs/operations', method: 'get', params })
}

export function listLoginLogs(params: LoginLogQuery): Promise<PageResult<LoginLog>> {
  return request<PageResult<LoginLog>>({ url: '/logs/logins', method: 'get', params })
}
