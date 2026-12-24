import type { PageQuery } from '@/types/api'
import type { Permission } from '@/types/permission'

export interface RoleBrief {
  id: number
  name: string
  code: string
}

export interface Role extends RoleBrief {
  description: string | null
  is_builtin: boolean
  permissions: Permission[]
  created_at: string
  updated_at: string
}

export interface RoleQuery extends PageQuery {
  keyword?: string
}

export interface RoleCreatePayload {
  name: string
  code: string
  description?: string | null
  permission_ids?: number[]
}

export interface RoleUpdatePayload {
  name?: string
  code?: string
  description?: string | null
  permission_ids?: number[]
}
