import type { PageQuery } from '@/types/api'

export type TagType = 'primary' | 'success' | 'warning' | 'danger' | 'info'

export interface DictItem {
  id: number
  dict_type_id: number
  label: string
  value: string
  sort: number
  is_enabled: boolean
  tag_type: TagType | null
  description: string | null
  created_at: string
  updated_at: string
}

export interface DictType {
  id: number
  name: string
  code: string
  description: string | null
  is_enabled: boolean
  items: DictItem[]
  created_at: string
  updated_at: string
}

export interface DictTypeQuery extends PageQuery {
  keyword?: string
  is_enabled?: boolean
}

export interface DictTypeCreatePayload {
  name: string
  code: string
  description?: string | null
  is_enabled?: boolean
}

export interface DictTypeUpdatePayload {
  name?: string
  code?: string
  description?: string | null
  is_enabled?: boolean
}

export interface DictItemCreatePayload {
  label: string
  value: string
  sort?: number
  is_enabled?: boolean
  tag_type?: TagType | null
  description?: string | null
}

export interface DictItemUpdatePayload {
  label?: string
  value?: string
  sort?: number
  is_enabled?: boolean
  tag_type?: TagType | null
  description?: string | null
}
