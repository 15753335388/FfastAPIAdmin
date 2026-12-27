import type { RouteRecordRaw, Router } from 'vue-router'

import type { MenuNode } from '@/types/menu'

// 以 glob 方式收集全部视图，新增页面只需放入 views 目录并在菜单中填写组件路径
const viewModules = import.meta.glob('../views/**/*.vue')
const fallbackView = () => import('@/views/error/NotFoundView.vue')

let appRouter: Router | null = null
let dynamicRouteNames: string[] = []

export function configureDynamicRouter(router: Router): void {
  appRouter = router
}

function resolveView(component: string | null) {
  if (!component) return fallbackView
  const key = `../views/${component.replace(/^\/+/, '')}.vue`
  const loader = viewModules[key]
  if (!loader) {
    console.warn(`未找到菜单组件：${component}`)
    return fallbackView
  }
  return loader
}

function collectMenuNodes(nodes: MenuNode[], result: MenuNode[]): void {
  for (const node of nodes) {
    if (node.type === 'menu' && node.path && node.component) {
      result.push(node)
    }
    if (node.children.length > 0) {
      collectMenuNodes(node.children, result)
    }
  }
}

export function resetDynamicRoutes(): void {
  if (!appRouter) return
  for (const name of dynamicRouteNames) {
    if (appRouter.hasRoute(name)) {
      appRouter.removeRoute(name)
    }
  }
  dynamicRouteNames = []
}

/** 根据菜单树重新注册动态路由；布局路由名称固定为 layout。 */
export function installDynamicRoutes(menus: MenuNode[]): void {
  if (!appRouter) return
  resetDynamicRoutes()

  const menuNodes: MenuNode[] = []
  collectMenuNodes(menus, menuNodes)
  for (const menu of menuNodes) {
    const routeName = `dyn-${menu.id}`
    const route = {
      path: (menu.path ?? '').replace(/^\/+/, ''),
      name: routeName,
      component: resolveView(menu.component),
      meta: {
        title: menu.name,
        permission: menu.permission_code ?? undefined,
      },
    } as RouteRecordRaw
    appRouter.addRoute('layout', route)
    dynamicRouteNames.push(routeName)
  }
}
