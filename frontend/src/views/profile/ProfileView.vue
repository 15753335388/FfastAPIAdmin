<script setup lang="ts">
import { computed } from 'vue'
import { Avatar, Key, Tickets } from '@element-plus/icons-vue'

import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/datetime'

const auth = useAuthStore()

const user = computed(() => auth.user)
const displayName = computed(() => user.value?.nickname || user.value?.username || '用户')
const permissions = computed(() => user.value?.permissions ?? [])
</script>

<template>
  <div>
    <PageHeader title="个人中心" description="查看当前登录账号的基础资料、角色和权限范围。" />

    <section class="profile-hero page-card">
      <div class="profile-hero__avatar">{{ displayName.slice(0, 1).toUpperCase() }}</div>
      <div class="profile-hero__body">
        <div class="profile-hero__name">
          <h2>{{ displayName }}</h2>
          <el-tag v-if="user?.is_superuser" type="primary" effect="dark" round>超级管理员</el-tag>
          <el-tag :type="user?.is_active ? 'success' : 'danger'" effect="plain" round>
            {{ user?.is_active ? '账号正常' : '账号已停用' }}
          </el-tag>
        </div>
        <p class="muted-text">
          @{{ user?.username }} · 加入于 {{ formatDateTime(user?.created_at) }}
        </p>
      </div>
    </section>

    <div class="profile-grid">
      <section class="page-card">
        <div class="section-title">
          <el-icon><Avatar /></el-icon>
          <h3>账号资料</h3>
        </div>

        <el-descriptions :column="1" border>
          <el-descriptions-item label="用户名">{{ user?.username }}</el-descriptions-item>
          <el-descriptions-item label="昵称">{{ user?.nickname || '-' }}</el-descriptions-item>
          <el-descriptions-item label="邮箱">{{ user?.email || '-' }}</el-descriptions-item>
          <el-descriptions-item label="账号状态">
            {{ user?.is_active ? '启用' : '停用' }}
          </el-descriptions-item>
          <el-descriptions-item label="最近更新">
            {{ formatDateTime(user?.updated_at) }}
          </el-descriptions-item>
        </el-descriptions>
      </section>

      <section class="page-card">
        <div class="section-title">
          <el-icon><Tickets /></el-icon>
          <h3>已绑定角色</h3>
        </div>

        <div v-if="user?.roles.length" class="role-list">
          <div v-for="role in user.roles" :key="role.id" class="role-item">
            <div>
              <p class="role-item__name">{{ role.name }}</p>
              <p class="role-item__code">{{ role.code }}</p>
            </div>
            <el-tag effect="plain" size="small">{{ role.code }}</el-tag>
          </div>
        </div>
        <el-empty v-else description="尚未绑定任何角色" :image-size="72" />
      </section>
    </div>

    <section class="page-card">
      <div class="section-title">
        <el-icon><Key /></el-icon>
        <h3>权限范围</h3>
        <span class="muted-text">{{
          auth.isSuperuser ? '超级管理员不受权限码限制' : `共 ${permissions.length} 项`
        }}</span>
      </div>

      <el-alert
        v-if="auth.isSuperuser"
        class="permission-note"
        type="info"
        :closable="false"
        show-icon
        title="当前账号为超级管理员，可访问全部受保护接口和页面。"
      />

      <div v-if="permissions.length" class="permission-tags">
        <el-tag v-for="code in permissions" :key="code" effect="plain" round>{{ code }}</el-tag>
      </div>
      <el-empty
        v-else-if="!auth.isSuperuser"
        description="当前账号还没有可用权限"
        :image-size="72"
      />
    </section>
  </div>
</template>

<style scoped>
.profile-hero {
  display: flex;
  gap: 16px;
  align-items: center;
}

.profile-hero__avatar {
  display: grid;
  flex-shrink: 0;
  place-items: center;
  width: 60px;
  height: 60px;
  font-size: 22px;
  font-weight: 600;
  color: #fff;
  background: linear-gradient(135deg, #3b82f6, #1d4ed8);
  border-radius: 50%;
}

.profile-hero__name {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.profile-hero__name h2 {
  font-size: 20px;
  font-weight: 600;
}

.profile-hero__body .muted-text {
  margin-top: 6px;
}

.profile-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr);
  gap: 16px;
  margin: 16px 0;
}

.profile-grid .page-card + .page-card {
  margin-top: 0;
}

.section-title {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 16px;
}

.section-title h3 {
  font-size: 15px;
  font-weight: 600;
}

.section-title > span {
  margin-left: auto;
}

.section-title .el-icon {
  color: #2563eb;
}

.role-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.role-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 14px;
  background: #f8fafc;
  border: 1px solid var(--app-border);
  border-radius: 10px;
}

.role-item__name {
  font-size: 14px;
  font-weight: 500;
}

.role-item__code {
  margin-top: 2px;
  font-size: 12px;
  color: var(--app-text-secondary);
}

.permission-note {
  margin-bottom: 14px;
}

.permission-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

@media (max-width: 900px) {
  .profile-grid {
    grid-template-columns: 1fr;
  }
}
</style>
