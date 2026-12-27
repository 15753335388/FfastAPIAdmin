import { request } from '@/api/client'
import type { PageResult } from '@/types/api'
import type {
  ConfigCreatePayload,
  ConfigQuery,
  ConfigUpdatePayload,
  SystemConfig,
} from '@/types/config'

export function listConfigs(params: ConfigQuery): Promise<PageResult<SystemConfig>> {
  return request<PageResult<SystemConfig>>({ url: '/configs', method: 'get', params })
}

export function getConfig(id: number): Promise<SystemConfig> {
  return request<SystemConfig>({ url: `/configs/${id}`, method: 'get' })
}

export function createConfig(payload: ConfigCreatePayload): Promise<SystemConfig> {
  return request<SystemConfig>({ url: '/configs', method: 'post', data: payload })
}

export function updateConfig(id: number, payload: ConfigUpdatePayload): Promise<SystemConfig> {
  return request<SystemConfig>({ url: `/configs/${id}`, method: 'patch', data: payload })
}

export function deleteConfig(id: number): Promise<null> {
  return request<null>({ url: `/configs/${id}`, method: 'delete' })
}

export function getPublicConfigs(): Promise<Record<string, string>> {
  return request<Record<string, string>>({ url: '/configs/public', method: 'get' })
}
