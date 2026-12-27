import { request } from '@/api/client'
import type { PageResult } from '@/types/api'
import type {
  ResetPasswordPayload,
  User,
  UserCreatePayload,
  UserQuery,
  UserUpdatePayload,
} from '@/types/user'

export function listUsers(params: UserQuery): Promise<PageResult<User>> {
  return request<PageResult<User>>({ url: '/users', method: 'get', params })
}

export function getUser(id: number): Promise<User> {
  return request<User>({ url: `/users/${id}`, method: 'get' })
}

export function createUser(payload: UserCreatePayload): Promise<User> {
  return request<User>({ url: '/users', method: 'post', data: payload })
}

export function updateUser(id: number, payload: UserUpdatePayload): Promise<User> {
  return request<User>({ url: `/users/${id}`, method: 'patch', data: payload })
}

export function resetUserPassword(id: number, payload: ResetPasswordPayload): Promise<null> {
  return request<null>({ url: `/users/${id}/reset-password`, method: 'post', data: payload })
}

export function forceLogoutUser(id: number): Promise<null> {
  return request<null>({ url: `/users/${id}/force-logout`, method: 'post' })
}

export function deleteUser(id: number): Promise<null> {
  return request<null>({ url: `/users/${id}`, method: 'delete' })
}
