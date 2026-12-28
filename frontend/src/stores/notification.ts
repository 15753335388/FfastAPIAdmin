import { ref } from 'vue'
import { defineStore } from 'pinia'

import { getUnreadCount } from '@/api/notifications'

export const useNotificationStore = defineStore('notification', () => {
  const unreadCount = ref(0)

  /** 拉取未读通知数；轮询失败保持上次数值，不弹错误提示。 */
  async function fetchUnreadCount(): Promise<void> {
    try {
      const data = await getUnreadCount()
      unreadCount.value = data.count
    } catch {
      // 忽略偶发网络/鉴权错误，避免后台轮询反复打扰用户
    }
  }

  function reset(): void {
    unreadCount.value = 0
  }

  return { unreadCount, fetchUnreadCount, reset }
})
