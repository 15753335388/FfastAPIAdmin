import { http, request } from '@/api/client'
import type { PageResult } from '@/types/api'
import type {
  ResetPasswordPayload,
  User,
  UserCreatePayload,
  UserExportQuery,
  UserImportResult,
  UserQuery,
  UserUpdatePayload,
} from '@/types/user'
import { parseContentDisposition } from '@/utils/file'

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

/** 按当前筛选条件导出用户 Excel；错误响应若是 JSON Blob，会由 client 拦截器还原为 ApiError。 */
export async function exportUsers(
  params: UserExportQuery,
): Promise<{ blob: Blob; filename: string }> {
  const response = await http.get<Blob>('/users/export', {
    params,
    responseType: 'blob',
    timeout: 0,
  })
  const filename =
    parseContentDisposition(response.headers['content-disposition'] as string | undefined) ??
    'users.xlsx'
  return { blob: response.data, filename }
}

export async function downloadUserImportTemplate(): Promise<{ blob: Blob; filename: string }> {
  const response = await http.get<Blob>('/users/import-template', {
    responseType: 'blob',
    timeout: 0,
  })
  const filename =
    parseContentDisposition(response.headers['content-disposition'] as string | undefined) ??
    'user-import-template.xlsx'
  return { blob: response.data, filename }
}

/** 上传按模板填写的 .xlsx；不手动设置 Content-Type，交给浏览器生成 multipart boundary。 */
export function importUsers(file: File): Promise<UserImportResult> {
  const form = new FormData()
  form.append('file', file)
  return request<UserImportResult>({
    url: '/users/import',
    method: 'post',
    data: form,
    timeout: 0,
  })
}
