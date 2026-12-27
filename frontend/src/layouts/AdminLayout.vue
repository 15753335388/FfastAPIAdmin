<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown, Expand, Fold, SwitchButton } from '@element-plus/icons-vue'

import AppSidebar from '@/components/AppSidebar.vue'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const collapsed = ref(false)
const isMobile = ref(false)
const drawerOpen = ref(false)
let mediaQuery: MediaQueryList | null = null

function syncMobile(event?: MediaQueryListEvent): void {
  isMobile.value = event ? event.matches : (mediaQuery?.matches ?? false)
  if (!isMobile.value) drawerOpen.value = false
}

onMounted(() => {
  mediaQuery = window.matchMedia('(max-width: 900px)')
  syncMobile()
  mediaQuery.addEventListener('change', syncMobile)
})

onBeforeUnmount(() => {
  mediaQuery?.removeEventListener('change', syncMobile)
})

const displayName = computed(() => auth.user?.nickname || auth.user?.username || '用户')
const initial = computed(() => displayName.value.slice(0, 1).toUpperCase())
const roleText = computed(() => {
  const names = auth.user?.roles.map((role) => role.name) ?? []
  if (names.length > 0) return names.join(' · ')
  return auth.isSuperuser ? '超级管理员' : '普通用户'
})
const pageTitle = computed(() => route.meta.title ?? '')
const toggleIcon = computed(() => (isMobile.value || collapsed.value ? Expand : Fold))

function toggleSidebar(): void {
  if (isMobile.value) {
    drawerOpen.value = true
  } else {
    collapsed.value = !collapsed.value
  }
}

async function handleCommand(command: string): Promise<void> {
  if (command === 'profile') {
    await router.push('/profile')
    return
  }

  if (command === 'change-password') {
    await router.push({ name: 'change-password' })
    return
  }

  if (command === 'logout') {
    try {
      await ElMessageBox.confirm('确定退出当前账号吗？', '退出登录', {
        type: 'warning',
        confirmButtonText: '退出登录',
        cancelButtonText: '取消',
      })
    } catch {
      return
    }
    await auth.logout()
    ElMessage.success('已退出登录')
    await router.replace({ name: 'login' })
  }
}
</script>

<template>
  <div class="admin-shell">
    <aside
      v-if="!isMobile"
      class="admin-shell__aside"
      :style="{ width: collapsed ? '64px' : '232px' }"
    >
      <AppSidebar :collapsed="collapsed" />
    </aside>

    <el-drawer
      v-model="drawerOpen"
      direction="ltr"
      :with-header="false"
      size="232px"
      class="mobile-nav-drawer"
    >
      <AppSidebar @select="drawerOpen = false" />
    </el-drawer>

    <div class="admin-shell__main">
      <header class="topbar">
        <div class="topbar__left">
          <el-button text circle aria-label="切换导航" @click="toggleSidebar">
            <el-icon :size="18"><component :is="toggleIcon" /></el-icon>
          </el-button>
          <span class="topbar__title">{{ pageTitle }}</span>
        </div>

        <div class="topbar__right">
          <el-dropdown trigger="click" @command="handleCommand">
            <div class="user-chip" role="button" tabindex="0">
              <div class="user-chip__avatar">{{ initial }}</div>
              <div class="user-chip__meta">
                <span class="user-chip__name">{{ displayName }}</span>
                <span class="user-chip__role">{{ roleText }}</span>
              </div>
              <el-icon class="user-chip__arrow"><ArrowDown /></el-icon>
            </div>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="profile">个人中心</el-dropdown-item>
                <el-dropdown-item command="change-password">修改密码</el-dropdown-item>
                <el-dropdown-item divided command="logout">
                  <el-icon><SwitchButton /></el-icon>
                  退出登录
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <main class="admin-content">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" :key="route.path" />
          </transition>
        </router-view>
      </main>
    </div>
  </div>
</template>

<style scoped>
.admin-shell {
  display: flex;
  height: 100vh;
  overflow: hidden;
  background: var(--app-bg);
}

.admin-shell__aside {
  flex-shrink: 0;
  height: 100%;
  overflow: hidden;
  transition: width 0.2s ease;
}

.admin-shell__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  height: 100%;
}

.topbar {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: space-between;
  height: 64px;
  padding: 0 24px;
  background: var(--app-surface);
  border-bottom: 1px solid var(--app-border);
}

.topbar__left,
.topbar__right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.topbar__title {
  font-size: 16px;
  font-weight: 600;
}

.user-chip {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 4px 8px;
  cursor: pointer;
  border-radius: 8px;
  outline: none;
  transition: background-color 0.15s ease;
}

.user-chip:hover,
.user-chip:focus-visible {
  background: #f1f5f9;
}

.user-chip__avatar {
  display: grid;
  flex-shrink: 0;
  place-items: center;
  width: 34px;
  height: 34px;
  font-size: 13px;
  font-weight: 600;
  color: #fff;
  background: linear-gradient(135deg, #3b82f6, #1d4ed8);
  border-radius: 50%;
}

.user-chip__meta {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.25;
}

.user-chip__name {
  font-size: 13px;
  font-weight: 600;
  color: var(--app-text);
}

.user-chip__role {
  max-width: 180px;
  overflow: hidden;
  font-size: 12px;
  color: var(--app-text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-chip__arrow {
  color: #94a3b8;
}

.admin-content {
  flex: 1;
  padding: 24px;
  overflow-y: auto;
}

@media (max-width: 768px) {
  .topbar {
    padding: 0 12px;
  }

  .admin-content {
    padding: 16px;
  }

  .user-chip__meta {
    display: none;
  }

  .user-chip__arrow {
    display: none;
  }
}
</style>
