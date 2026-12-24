import { request } from '@/api/client'
import type { Permission } from '@/types/permission'

export function listPermissions(): Promise<Permission[]> {
  return request<Permission[]>({ url: '/permissions', method: 'get' })
}
