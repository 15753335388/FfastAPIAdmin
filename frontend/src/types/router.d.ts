import 'vue-router'

declare module 'vue-router' {
  interface RouteMeta {
    /** 浏览器标题与顶部栏显示名称 */
    title?: string
    /** 是否要求登录；父路由设置后子路由自动继承 */
    requiresAuth?: boolean
    /** 访问该页面所需的权限码；未设置表示登录即可访问 */
    permission?: string
  }
}

export {}
