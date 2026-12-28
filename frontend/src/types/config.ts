import type { PageQuery } from '@/types/api'

export type ConfigValueType = 'string' | 'number' | 'boolean' | 'json'

export interface SystemConfig {
  id: number
  key: string
  name: string
  value: string
  value_type: ConfigValueType
  group_name: string
  description: string | null
  is_builtin: boolean
  is_public: boolean
  created_at: string
  updated_at: string
}

export interface ConfigQuery extends PageQuery {
  keyword?: string
  group_name?: string
}

export interface ConfigCreatePayload {
  key: string
  name: string
  value: string
  value_type: ConfigValueType
  group_name: string
  description?: string | null
  is_public?: boolean
}

export interface ConfigUpdatePayload {
  name?: string
  value?: string
  value_type?: ConfigValueType
  group_name?: string
  description?: string | null
  is_public?: boolean
}
