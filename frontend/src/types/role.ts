import type { PageQuery } from '@/types/api'
import type { Permission } from '@/types/permission'

export type RoleDataScope = 'all' | 'dept' | 'dept_and_children' | 'self'

export interface RoleBrief {
  id: number
  name: string
  code: string
}

export interface Role extends RoleBrief {
  description: string | null
  is_builtin: boolean
  data_scope: RoleDataScope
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
  data_scope?: RoleDataScope
}

export interface RoleUpdatePayload {
  name?: string
  code?: string
  description?: string | null
  permission_ids?: number[]
  data_scope?: RoleDataScope
}
