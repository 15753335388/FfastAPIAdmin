<script setup lang="ts">
import { computed, type Component } from 'vue'
import { useRoute } from 'vue-router'
import { Avatar, DataBoard, Monitor, UserFilled } from '@element-plus/icons-vue'

import { useAuthStore } from '@/stores/auth'

withDefaults(defineProps<{ collapsed?: boolean }>(), { collapsed: false })

const emit = defineEmits<{ select: [path: string] }>()
const route = useRoute()
const auth = useAuthStore()

interface MenuItem {
  path: string
  label: string
  icon: Component
  permission?: string
}

const allItems: MenuItem[] = [
  { path: '/dashboard', label: '工作台', icon: DataBoard },
  { path: '/users', label: '用户管理', icon: Monitor, permission: 'user:list' },
  { path: '/roles', label: '角色管理', icon: UserFilled, permission: 'role:list' },
  { path: '/profile', label: '个人中心', icon: Avatar },
]

const items = computed(() =>
  allItems.filter((item) => !item.permission || auth.hasPermission(item.permission)),
)

function handleSelect(path: string): void {
  emit('select', path)
}
</script>

<template>
  <div class="sidebar" :class="{ 'sidebar--collapsed': collapsed }">
    <div class="sidebar__brand">
      <div class="sidebar__logo">FA</div>
      <span v-if="!collapsed" class="sidebar__name">FastAPI Admin</span>
    </div>

    <el-menu
      router
      class="sidebar__menu"
      :default-active="route.path"
      :collapse="collapsed"
      :collapse-transition="false"
      background-color="transparent"
      text-color="#cbd5e1"
      active-text-color="#ffffff"
      @select="handleSelect"
    >
      <el-menu-item v-for="item in items" :key="item.path" :index="item.path">
        <el-icon><component :is="item.icon" /></el-icon>
        <template #title>{{ item.label }}</template>
      </el-menu-item>
    </el-menu>

    <div v-if="!collapsed" class="sidebar__footer">管理后台 · v0.1.0</div>
  </div>
</template>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  height: 100%;
  color: #e2e8f0;
  background: var(--app-sidebar-bg);
}

.sidebar__brand {
  display: flex;
  gap: 10px;
  align-items: center;
  height: 64px;
  padding: 0 16px;
  overflow: hidden;
  border-bottom: 1px solid var(--app-sidebar-border);
}

.sidebar__logo {
  display: grid;
  flex: 0 0 34px;
  place-items: center;
  width: 34px;
  height: 34px;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.02em;
  color: #fff;
  background: linear-gradient(135deg, #3b82f6, #1d4ed8);
  border-radius: 9px;
}

.sidebar__name {
  overflow: hidden;
  font-size: 15px;
  font-weight: 600;
  white-space: nowrap;
}

.sidebar__menu {
  flex: 1;
  padding-top: 8px;
  overflow-x: hidden;
  overflow-y: auto;
  border-right: none;
}

.sidebar--collapsed .sidebar__brand {
  justify-content: center;
  padding: 0;
}

.sidebar :deep(.el-menu-item) {
  height: 44px;
  margin: 4px 8px;
  line-height: 44px;
  border-radius: 8px;
}

.sidebar :deep(.el-menu-item:hover) {
  background: rgba(148, 163, 184, 0.12);
}

.sidebar :deep(.el-menu-item.is-active) {
  background: linear-gradient(90deg, #2563eb, #1d4ed8);
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.28);
}

.sidebar :deep(.el-menu--collapse) {
  width: 100%;
}

.sidebar :deep(.el-menu--collapse .el-menu-item) {
  justify-content: center;
  padding: 0;
}

.sidebar__footer {
  padding: 14px 16px;
  font-size: 12px;
  color: #64748b;
  border-top: 1px solid var(--app-sidebar-border);
}
</style>
