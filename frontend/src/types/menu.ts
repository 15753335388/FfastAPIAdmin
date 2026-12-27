export type MenuType = 'dir' | 'menu' | 'button'

export interface MenuNode {
  id: number
  parent_id: number | null
  name: string
  type: MenuType
  path: string | null
  component: string | null
  permission_code: string | null
  icon: string | null
  sort: number
  is_enabled: boolean
  is_visible: boolean
  is_builtin: boolean
  description: string | null
  children: MenuNode[]
  created_at: string
  updated_at: string
}

export interface MenuCreatePayload {
  parent_id?: number | null
  name: string
  type: MenuType
  path?: string | null
  component?: string | null
  permission_code?: string | null
  icon?: string | null
  sort?: number
  is_enabled?: boolean
  is_visible?: boolean
  description?: string | null
}

export interface MenuUpdatePayload {
  parent_id?: number | null
  name?: string
  type?: MenuType
  path?: string | null
  component?: string | null
  permission_code?: string | null
  icon?: string | null
  sort?: number
  is_enabled?: boolean
  is_visible?: boolean
  description?: string | null
}
