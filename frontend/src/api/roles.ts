import { request } from '@/api/client'
import type { PageResult } from '@/types/api'
import type { Role, RoleCreatePayload, RoleQuery, RoleUpdatePayload } from '@/types/role'

export function listRoles(params: RoleQuery): Promise<PageResult<Role>> {
  return request<PageResult<Role>>({ url: '/roles', method: 'get', params })
}

export function getRole(id: number): Promise<Role> {
  return request<Role>({ url: `/roles/${id}`, method: 'get' })
}

export function createRole(payload: RoleCreatePayload): Promise<Role> {
  return request<Role>({ url: '/roles', method: 'post', data: payload })
}

export function updateRole(id: number, payload: RoleUpdatePayload): Promise<Role> {
  return request<Role>({ url: `/roles/${id}`, method: 'patch', data: payload })
}

export function deleteRole(id: number): Promise<null> {
  return request<null>({ url: `/roles/${id}`, method: 'delete' })
}

/** 表单中的角色选项；后端 page_size 上限为 100。 */
export async function listRoleOptions(): Promise<Role[]> {
  const page = await listRoles({ page: 1, page_size: 100 })
  return page.items
}
