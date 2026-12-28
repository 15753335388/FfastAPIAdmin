import type { PageQuery } from '@/types/api'
import type { DepartmentBrief } from '@/types/department'
import type { RoleBrief } from '@/types/role'

export interface User {
  id: number
  username: string
  nickname: string | null
  email: string | null
  is_active: boolean
  is_superuser: boolean
  must_change_password: boolean
  password_changed_at: string | null
  dept_id: number | null
  department: DepartmentBrief | null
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
  dept_id?: number | null
  is_active?: boolean
  is_superuser?: boolean
}

export interface UserUpdatePayload {
  username?: string
  nickname?: string | null
  email?: string | null
  role_ids?: number[]
  dept_id?: number | null
  is_active?: boolean
  is_superuser?: boolean
}

export interface ResetPasswordPayload {
  new_password: string
}

export interface UserExportQuery {
  keyword?: string
  is_active?: boolean
}

export interface UserImportError {
  row: number
  field: string | null
  message: string
}

export interface UserImportResult {
  total_rows: number
  created: number
  errors: UserImportError[]
}
