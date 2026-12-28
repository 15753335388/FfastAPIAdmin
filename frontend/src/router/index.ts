import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

import { configureDynamicRouter, installDynamicRoutes, resetDynamicRoutes } from '@/router/dynamic'
import { useAuthStore } from '@/stores/auth'
import { useMenuStore } from '@/stores/menu'
import { getAccessToken } from '@/utils/auth-storage'
import { safeRedirect } from '@/utils/navigation'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/login/LoginView.vue'),
    meta: { title: '登录' },
  },
  {
    path: '/',
    name: 'layout',
    component: () => import('@/layouts/AdminLayout.vue'),
    redirect: '/dashboard',
    meta: { requiresAuth: true },
    children: [
      // 强制改密页保持静态，避免依赖动态菜单加载
      {
        path: 'change-password',
        name: 'change-password',
        component: () => import('@/views/auth/ChangePasswordView.vue'),
        meta: { title: '修改密码' },
      },
    ],
  },
  {
    path: '/403',
    name: 'forbidden',
    component: () => import('@/views/error/ForbiddenView.vue'),
    meta: { title: '无访问权限' },
  },
  {
    path: '/404',
    name: 'not-found',
    component: () => import('@/views/error/NotFoundView.vue'),
    meta: { title: '页面不存在' },
  },
  {
    // 不直接重定向，便于守卫在动态路由加载后按原路径重试
    path: '/:pathMatch(.*)*',
    name: 'catch-all',
    component: () => import('@/views/error/NotFoundView.vue'),
    meta: { title: '页面不存在' },
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})
configureDynamicRouter(router)

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  const menuStore = useMenuStore()

  // 已登录用户打开登录页时直接进入目标页；令牌失效则清理后停留在登录页
  if (to.name === 'login' && getAccessToken()) {
    if (!auth.user) {
      try {
        await auth.fetchMe()
      } catch {
        auth.clearSession()
        return true
      }
    }
    if (auth.user) {
      if (auth.user.must_change_password) return { name: 'change-password' }
      if (!menuStore.loaded) {
        try {
          await menuStore.loadMenus()
        } catch {
          // 菜单加载失败时仍尝试跳转，目标路由不存在会进入 404
        }
      }
      return safeRedirect(to.query.redirect)
    }
  }

  // 动态路由尚未注册时，未知路径会先命中 catch-all；登录后加载菜单并重试原路径
  if (to.name === 'catch-all' && getAccessToken() && !menuStore.loaded) {
    if (!auth.user) {
      try {
        await auth.fetchMe()
      } catch {
        auth.clearSession()
        return { name: 'login', query: { redirect: to.fullPath } }
      }
    }
    if (auth.user?.must_change_password) return { name: 'change-password' }
    try {
      await menuStore.loadMenus()
    } catch {
      // 菜单加载失败后允许进入 404
    }
    return { path: to.fullPath, replace: true }
  }

  const requiresAuth = to.matched.some((record) => record.meta.requiresAuth)
  if (!requiresAuth) return true

  if (!getAccessToken()) {
    if (menuStore.loaded) menuStore.reset()
    return { name: 'login', query: { redirect: to.fullPath } }
  }

  if (!auth.user) {
    try {
      await auth.fetchMe()
    } catch {
      auth.clearSession()
      return { name: 'login', query: { redirect: to.fullPath } }
    }
  }

  if (auth.user?.must_change_password && to.name !== 'change-password') {
    return { name: 'change-password' }
  }

  if (!menuStore.loaded) {
    try {
      await menuStore.loadMenus()
    } catch {
      // 菜单加载失败时继续，未匹配路由进入 404
    }
    return { path: to.fullPath, replace: true }
  }

  if (to.meta.permission && !auth.hasPermission(to.meta.permission)) {
    return { name: 'forbidden' }
  }

  return true
})

router.afterEach((to) => {
  document.title = to.meta.title ? `${to.meta.title} - FastAPI Admin` : 'FastAPI Admin'
})

export { installDynamicRoutes, resetDynamicRoutes }
export default router
