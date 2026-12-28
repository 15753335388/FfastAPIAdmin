import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import * as authApi from '@/api/auth'
import type { LoginPayload } from '@/types/auth'
import { useMenuStore } from '@/stores/menu'
import { useNotificationStore } from '@/stores/notification'
import type { User } from '@/types/user'
import { clearTokens, getAccessToken, getRefreshToken, setTokens } from '@/utils/auth-storage'
import { hasPermission as checkPermission } from '@/utils/permission'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)

  const isLoggedIn = computed(() => Boolean(getAccessToken() && user.value))
  const isSuperuser = computed(() => user.value?.is_superuser ?? false)

  async function login(payload: LoginPayload): Promise<void> {
    const tokens = await authApi.login(payload)
    setTokens(tokens)
    await fetchMe()
  }

  async function fetchMe(): Promise<User> {
    try {
      const current = await authApi.getCurrentUser()
      user.value = current
      return current
    } catch (error) {
      user.value = null
      throw error
    }
  }

  function clearSession(): void {
    clearTokens()
    user.value = null
    useMenuStore().reset()
    useNotificationStore().reset()
  }

  async function logout(): Promise<void> {
    try {
      if (getAccessToken()) {
        await authApi.logout(getRefreshToken())
      }
    } catch {
      // 服务端注销失败（如令牌已过期）也应清理本地会话
    } finally {
      clearSession()
    }
  }

  function hasPermission(required?: string | string[] | null): boolean {
    return checkPermission(user.value, required)
  }

  return {
    user,
    isLoggedIn,
    isSuperuser,
    login,
    fetchMe,
    clearSession,
    logout,
    hasPermission,
  }
})
