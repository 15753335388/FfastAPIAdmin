import { request } from '@/api/client'
import type { MenuCreatePayload, MenuNode, MenuUpdatePayload } from '@/types/menu'

export function listMenus(): Promise<MenuNode[]> {
  return request<MenuNode[]>({ url: '/menus', method: 'get' })
}

export function getMyMenus(): Promise<MenuNode[]> {
  return request<MenuNode[]>({ url: '/menus/my', method: 'get' })
}

export function getMenu(id: number): Promise<MenuNode> {
  return request<MenuNode>({ url: `/menus/${id}`, method: 'get' })
}

export function createMenu(payload: MenuCreatePayload): Promise<MenuNode> {
  return request<MenuNode>({ url: '/menus', method: 'post', data: payload })
}

export function updateMenu(id: number, payload: MenuUpdatePayload): Promise<MenuNode> {
  return request<MenuNode>({ url: `/menus/${id}`, method: 'patch', data: payload })
}

export function deleteMenu(id: number): Promise<null> {
  return request<null>({ url: `/menus/${id}`, method: 'delete' })
}
