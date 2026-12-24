<script setup lang="ts">
import { useRouter } from 'vue-router'

defineProps<{
  code: string
  title: string
  description: string
}>()

const router = useRouter()

function goBack(): void {
  router.back()
}

function goHome(): void {
  router.push('/dashboard')
}
</script>

<template>
  <div class="error-page">
    <div class="error-card">
      <div class="error-card__brand">
        <span class="error-card__logo">FA</span>
        <span>FastAPI Admin</span>
      </div>
      <p class="error-card__code">{{ code }}</p>
      <h1>{{ title }}</h1>
      <p class="error-card__desc">{{ description }}</p>
      <div class="error-card__actions">
        <el-button @click="goBack">返回上一页</el-button>
        <el-button type="primary" @click="goHome">回到工作台</el-button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.error-page {
  display: grid;
  min-height: 100vh;
  padding: 24px;
  background: var(--app-bg);
  place-items: center;
}

.error-card {
  width: 100%;
  max-width: 480px;
  padding: 40px 36px;
  text-align: center;
  background: var(--app-surface);
  border: 1px solid var(--app-border);
  border-radius: 16px;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.06);
}

.error-card__brand {
  display: inline-flex;
  gap: 10px;
  align-items: center;
  font-size: 14px;
  font-weight: 600;
  color: var(--app-text-secondary);
}

.error-card__logo {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  font-size: 11px;
  font-weight: 700;
  color: #fff;
  background: linear-gradient(135deg, #3b82f6, #1d4ed8);
  border-radius: 8px;
}

.error-card__code {
  margin-top: 28px;
  font-size: 72px;
  font-weight: 700;
  line-height: 1;
  color: #dbeafe;
  letter-spacing: -0.04em;
}

.error-card h1 {
  margin-top: 12px;
  font-size: 22px;
  font-weight: 600;
}

.error-card__desc {
  margin-top: 10px;
  font-size: 14px;
  line-height: 1.7;
  color: var(--app-text-secondary);
}

.error-card__actions {
  display: flex;
  gap: 10px;
  justify-content: center;
  margin-top: 28px;
}
</style>
