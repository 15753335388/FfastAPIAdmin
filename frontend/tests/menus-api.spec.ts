import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { http } from '@/api/client'
import { createMenu, deleteMenu, getMyMenus, listMenus, updateMenu } from '@/api/menus'

const menu = {
  id: 1,
  parent_id: null,
  name: '用户管理',
  type: 'menu',
  path: '/users',
  component: 'users/UsersView',
  permission_code: 'user:list',
  icon: 'Monitor',
  sort: 1,
  is_enabled: true,
  is_visible: true,
  is_builtin: true,
  description: null,
  children: [],
  created_at: '2026-01-01T00:00:00',
  updated_at: '2026-01-01T00:00:00',
}

function ok(data: unknown) {
  return { code: 0, message: 'success', data, request_id: null }
}

describe('menus api', () => {
  let httpMock: MockAdapter

  beforeEach(() => {
    httpMock = new MockAdapter(http)
  })

  afterEach(() => {
    httpMock.restore()
  })

  it('获取完整菜单树与当前用户菜单', async () => {
    httpMock.onGet('/menus').reply(200, ok([menu]))
    httpMock.onGet('/menus/my').reply(200, ok([menu]))

    const all = await listMenus()
    expect(all[0]?.path).toBe('/users')

    const mine = await getMyMenus()
    expect(mine[0]?.permission_code).toBe('user:list')
  })

  it('创建、更新与删除菜单', async () => {
    httpMock.onPost('/menus').reply(201, ok(menu))
    httpMock.onPatch('/menus/1').reply(200, ok({ ...menu, name: '账号管理' }))
    httpMock.onDelete('/menus/1').reply(200, ok(null))

    const created = await createMenu({
      name: '用户管理',
      type: 'menu',
      path: '/users',
      component: 'users/UsersView',
      permission_code: 'user:list',
    })
    expect(created.id).toBe(1)

    const updated = await updateMenu(1, { name: '账号管理', is_visible: false })
    expect(updated.name).toBe('账号管理')

    await deleteMenu(1)
    expect(httpMock.history.delete[0]?.url).toBe('/menus/1')
  })
})
