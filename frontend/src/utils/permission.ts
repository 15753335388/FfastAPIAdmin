import type { Permission } from '@/types/permission'
import type { User } from '@/types/user'

export type PermissionSubject = Pick<User, 'is_superuser' | 'permissions'> | null | undefined

/**
 * 判断当前用户是否拥有所需权限。
 * - 超管直接放行；
 * - required 为空表示只要求已登录，不限制权限码；
 * - 传入数组时要求全部满足。
 */
export function hasPermission(
  subject: PermissionSubject,
  required?: string | string[] | null,
): boolean {
  if (!required || (Array.isArray(required) && required.length === 0)) return true
  if (!subject) return false
  if (subject.is_superuser) return true

  const needed = Array.isArray(required) ? required : [required]
  return needed.every((code) => subject.permissions.includes(code))
}

export interface PermissionGroup {
  resource: string
  label: string
  items: Permission[]
}

const RESOURCE_LABELS: Record<string, string> = {
  user: '用户管理',
  role: '角色管理',
  permission: '权限管理',
  file: '文件管理',
  log: '日志管理',
  config: '系统配置',
  dict: '数据字典',
  department: '组织架构',
  menu: '菜单管理',
  task: '任务管理',
  notification: '消息通知',
  email: '邮件发送',
  ops: '运维发布',
}

/** 按权限码前缀（冒号前的资源名）分组，未知资源回退为原始前缀。 */
export function groupPermissions(permissions: Permission[]): PermissionGroup[] {
  const groups = new Map<string, PermissionGroup>()

  for (const permission of permissions) {
    const resource = permission.code.split(':')[0] || 'other'
    let group = groups.get(resource)
    if (!group) {
      group = {
        resource,
        label: RESOURCE_LABELS[resource] ?? resource,
        items: [],
      }
      groups.set(resource, group)
    }
    group.items.push(permission)
  }

  return Array.from(groups.values())
}
