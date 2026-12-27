import { ref } from 'vue'
import { defineStore } from 'pinia'

import { getMyMenus } from '@/api/menus'
import { installDynamicRoutes, resetDynamicRoutes } from '@/router/dynamic'
import type { MenuNode } from '@/types/menu'

export const useMenuStore = defineStore('menu', () => {
  const menus = ref<MenuNode[]>([])
  const loaded = ref(false)

  async function loadMenus(): Promise<MenuNode[]> {
    try {
      const data = await getMyMenus()
      menus.value = data
      installDynamicRoutes(data)
      return data
    } catch (error) {
      menus.value = []
      resetDynamicRoutes()
      throw error
    } finally {
      loaded.value = true
    }
  }

  function reset(): void {
    menus.value = []
    loaded.value = false
    resetDynamicRoutes()
  }

  return { menus, loaded, loadMenus, reset }
})
