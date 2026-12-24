<script setup lang="ts">
import { computed, type Component } from 'vue'
import { Avatar, Monitor, UserFilled } from '@element-plus/icons-vue'

import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/datetime'

const auth = useAuthStore()

const displayName = computed(() => auth.user?.nickname || auth.user?.username || '用户')
const roleNames = computed(() => auth.user?.roles.map((role) => role.name) ?? [])
const permissionCount = computed(() =>
  auth.isSuperuser ? '全部' : (auth.user?.permissions.length ?? 0),
)

interface StatCard {
  label: string
  value: string | number
  hint: string
}

const stats = computed<StatCard[]>(() => [
  {
    label: '账号状态',
    value: auth.user?.is_active ? '正常' : '已停用',
    hint: '当前账号可正常访问系统',
  },
  {
    label: '已绑定角色',
    value: auth.user?.roles.length ?? 0,
    hint: roleNames.value.length > 0 ? roleNames.value.join('、') : '尚未绑定任何角色',
  },
  {
    label: '可用权限',
    value: permissionCount.value,
    hint: auth.isSuperuser ? '超级管理员不受权限码限制' : '通过角色聚合得到的权限数量',
  },
])

interface QuickLink {
  path: string
  title: string
  description: string
  icon: Component
  permission?: string
}

const allLinks: QuickLink[] = [
  {
    path: '/users',
    title: '用户管理',
    description: '维护后台账号、角色分配与启用状态',
    icon: Monitor,
    permission: 'user:list',
  },
  {
    path: '/roles',
    title: '角色管理',
    description: '配置角色及其可访问的权限集合',
    icon: UserFilled,
    permission: 'role:list',
  },
  {
    path: '/profile',
    title: '个人中心',
    description: '查看当前账号资料与已拥有的权限码',
    icon: Avatar,
  },
]

const quickLinks = computed(() =>
  allLinks.filter((link) => !link.permission || auth.hasPermission(link.permission)),
)
</script>

<template>
  <div>
    <PageHeader title="工作台" description="查看当前账号状态，并快速进入有权限使用的模块。" />

    <section class="welcome-banner">
      <div class="welcome-banner__avatar">{{ displayName.slice(0, 1).toUpperCase() }}</div>
      <div class="welcome-banner__body">
        <p class="welcome-banner__eyebrow">欢迎回来</p>
        <h2>{{ displayName }}</h2>
        <div class="welcome-banner__tags">
          <el-tag v-if="auth.isSuperuser" effect="dark" type="primary" round>超级管理员</el-tag>
          <el-tag v-for="role in roleNames" :key="role" effect="plain" round>{{ role }}</el-tag>
          <span class="welcome-banner__account">@{{ auth.user?.username }}</span>
        </div>
      </div>
      <div class="welcome-banner__since">
        <span>账号创建时间</span>
        <strong>{{ formatDateTime(auth.user?.created_at) }}</strong>
      </div>
    </section>

    <section class="stat-grid">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <p class="stat-card__label">{{ item.label }}</p>
        <p class="stat-card__value">{{ item.value }}</p>
        <p class="stat-card__hint">{{ item.hint }}</p>
      </article>
    </section>

    <section class="page-card">
      <div class="section-title">
        <h3>快捷入口</h3>
        <span>仅展示当前账号可访问的模块</span>
      </div>

      <div class="quick-grid">
        <router-link v-for="link in quickLinks" :key="link.path" :to="link.path" class="quick-card">
          <div class="quick-card__icon">
            <el-icon :size="20"><component :is="link.icon" /></el-icon>
          </div>
          <div>
            <p class="quick-card__title">{{ link.title }}</p>
            <p class="quick-card__desc">{{ link.description }}</p>
          </div>
        </router-link>
      </div>
    </section>
  </div>
</template>

<style scoped>
.welcome-banner {
  display: flex;
  gap: 18px;
  align-items: center;
  padding: 24px;
  margin-bottom: 16px;
  color: #e2e8f0;
  background:
    radial-gradient(circle at 90% 20%, rgba(59, 130, 246, 0.28), transparent 38%), #0f172a;
  border-radius: 14px;
}

.welcome-banner__avatar {
  display: grid;
  flex-shrink: 0;
  place-items: center;
  width: 56px;
  height: 56px;
  font-size: 20px;
  font-weight: 600;
  color: #fff;
  background: linear-gradient(135deg, #3b82f6, #1d4ed8);
  border-radius: 50%;
}

.welcome-banner__body {
  flex: 1;
  min-width: 0;
}

.welcome-banner__eyebrow {
  font-size: 12px;
  color: #94a3b8;
}

.welcome-banner__body h2 {
  margin-top: 2px;
  font-size: 20px;
  font-weight: 600;
  color: #fff;
}

.welcome-banner__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-top: 10px;
}

.welcome-banner__tags :deep(.el-tag) {
  color: #dbeafe;
  background: rgba(59, 130, 246, 0.18);
  border-color: rgba(96, 165, 250, 0.35);
}

.welcome-banner__account {
  font-size: 12px;
  color: #94a3b8;
}

.welcome-banner__since {
  display: flex;
  flex-shrink: 0;
  flex-direction: column;
  gap: 4px;
  padding-left: 24px;
  font-size: 12px;
  color: #94a3b8;
  border-left: 1px solid rgba(148, 163, 184, 0.2);
}

.welcome-banner__since strong {
  font-size: 13px;
  font-weight: 500;
  color: #e2e8f0;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.stat-card {
  padding: 20px;
  background: var(--app-surface);
  border: 1px solid var(--app-border);
  border-radius: 12px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}

.stat-card__label {
  font-size: 13px;
  color: var(--app-text-secondary);
}

.stat-card__value {
  margin-top: 8px;
  font-size: 28px;
  font-weight: 600;
  line-height: 1.2;
  color: var(--app-text);
}

.stat-card__hint {
  margin-top: 8px;
  overflow: hidden;
  font-size: 12px;
  color: #94a3b8;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.section-title {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 16px;
}

.section-title h3 {
  font-size: 16px;
  font-weight: 600;
}

.section-title span {
  font-size: 12px;
  color: var(--app-text-secondary);
}

.quick-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.quick-card {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  padding: 16px;
  border: 1px solid var(--app-border);
  border-radius: 10px;
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease,
    transform 0.15s ease;
}

.quick-card:hover {
  border-color: #bfdbfe;
  box-shadow: 0 6px 18px rgba(37, 99, 235, 0.08);
  transform: translateY(-1px);
}

.quick-card__icon {
  display: grid;
  flex-shrink: 0;
  place-items: center;
  width: 40px;
  height: 40px;
  color: #2563eb;
  background: #eff6ff;
  border-radius: 10px;
}

.quick-card__title {
  font-size: 14px;
  font-weight: 600;
}

.quick-card__desc {
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--app-text-secondary);
}

@media (max-width: 900px) {
  .stat-grid,
  .quick-grid {
    grid-template-columns: 1fr;
  }

  .welcome-banner {
    flex-wrap: wrap;
  }

  .welcome-banner__since {
    width: 100%;
    padding-top: 14px;
    padding-left: 0;
    border-top: 1px solid rgba(148, 163, 184, 0.2);
    border-left: none;
  }
}
</style>
