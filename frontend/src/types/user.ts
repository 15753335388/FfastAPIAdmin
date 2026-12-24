import type { PageQuery } from '@/types/api'
import type { RoleBrief } from '@/types/role'

export interface User {
  id: number
  username: string
  nickname: string | null
  email: string | null
  is_active: boolean
  is_superuser: boolean
  roles: RoleBrief[]
  permissions: string[]
  created_at: string
  updated_at: string
}

export interface UserQuery extends PageQuery {
  keyword?: string
  is_active?: boolean
}

export interface UserCreatePayload {
  username: string
  password: string
  nickname?: string | null
  email?: string | null
  role_ids?: number[]
  is_active?: boolean
  is_superuser?: boolean
}

export interface UserUpdatePayload {
  username?: string
  nickname?: string | null
  email?: string | null
  role_ids?: number[]
  is_active?: boolean
  is_superuser?: boolean
}

export interface ResetPasswordPayload {
  new_password: string
}
