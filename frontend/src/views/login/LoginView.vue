<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { CircleCheck, Lock, User } from '@element-plus/icons-vue'

import { getCaptcha } from '@/api/auth'
import { getErrorMessage } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import { safeRedirect } from '@/utils/navigation'

interface LoginForm {
  username: string
  password: string
  captcha_code: string
}

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const formRef = ref<FormInstance>()
const submitting = ref(false)
const form = reactive<LoginForm>({ username: '', password: '', captcha_code: '' })

const captchaRequired = ref(false)
const captchaId = ref('')
const captchaImage = ref('')
const captchaLoading = ref(false)

const rules = computed<FormRules>(() => ({
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
  ...(captchaRequired.value
    ? { captcha_code: [{ required: true, message: '请输入验证码', trigger: 'blur' }] }
    : {}),
}))

async function loadCaptcha(): Promise<void> {
  captchaLoading.value = true
  try {
    const data = await getCaptcha()
    captchaId.value = data.captcha_id
    captchaImage.value = data.image
    form.captcha_code = ''
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '获取验证码失败'))
  } finally {
    captchaLoading.value = false
  }
}

async function requireCaptcha(): Promise<void> {
  if (!captchaRequired.value) {
    captchaRequired.value = true
    await loadCaptcha()
    return
  }
  await loadCaptcha()
}

async function handleSubmit(): Promise<void> {
  if (!formRef.value || submitting.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    const payload = {
      username: form.username.trim(),
      password: form.password,
      ...(captchaRequired.value
        ? { captcha_id: captchaId.value, captcha_code: form.captcha_code.trim() }
        : {}),
    }
    await auth.login(payload)
    ElMessage.success('登录成功')
    if (auth.user?.must_change_password) {
      await router.replace({ name: 'change-password' })
    } else {
      await router.replace(safeRedirect(route.query.redirect))
    }
  } catch (error) {
    // 失败后展示验证码；达到阈值时服务端也会强制校验
    await requireCaptcha()
    ElMessage.error(getErrorMessage(error, '登录失败，请检查账号和密码'))
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <section class="login-hero">
      <div class="login-hero__brand">
        <div class="login-hero__logo">FA</div>
        <span>FastAPI Admin</span>
      </div>

      <div class="login-hero__content">
        <p class="login-hero__eyebrow">后台管理系统</p>
        <h1>清晰、可控的<br />管理后台起点</h1>
        <p class="login-hero__desc">
          基于 FastAPI 与 Vue 3 的前后端分离底座，内置账号认证、角色权限与统一接口约定。
        </p>

        <ul class="login-hero__points">
          <li>
            <el-icon><CircleCheck /></el-icon>
            <span>JWT 双令牌认证，账号停用即时生效</span>
          </li>
          <li>
            <el-icon><CircleCheck /></el-icon>
            <span>用户、角色、权限三级 RBAC 控制</span>
          </li>
          <li>
            <el-icon><CircleCheck /></el-icon>
            <span>统一响应结构、错误码与请求追踪</span>
          </li>
        </ul>
      </div>

      <p class="login-hero__footer">FastAPI · SQLAlchemy · Vue 3 · Element Plus</p>
    </section>

    <section class="login-panel">
      <div class="login-card">
        <div class="login-card__mobile-brand">
          <div class="login-hero__logo">FA</div>
          <span>FastAPI Admin</span>
        </div>

        <div class="login-card__header">
          <h2>欢迎登录</h2>
          <p>请使用管理员分配的账号访问管理后台</p>
        </div>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          size="large"
          @keyup.enter="handleSubmit"
        >
          <el-form-item label="用户名" prop="username">
            <el-input
              v-model="form.username"
              placeholder="请输入用户名"
              autocomplete="username"
              :prefix-icon="User"
              clearable
            />
          </el-form-item>

          <el-form-item label="密码" prop="password">
            <el-input
              v-model="form.password"
              type="password"
              placeholder="请输入密码"
              autocomplete="current-password"
              :prefix-icon="Lock"
              show-password
            />
          </el-form-item>

          <el-form-item v-if="captchaRequired" label="验证码" prop="captcha_code">
            <div class="captcha-row">
              <el-input
                v-model="form.captcha_code"
                placeholder="请输入右侧验证码"
                maxlength="6"
                autocomplete="off"
              />
              <button
                type="button"
                class="captcha-image"
                :disabled="captchaLoading"
                title="点击刷新验证码"
                @click="loadCaptcha"
              >
                <img v-if="captchaImage" :src="captchaImage" alt="验证码" />
                <span v-else>加载中</span>
              </button>
            </div>
          </el-form-item>

          <el-button
            class="login-card__submit"
            type="primary"
            :loading="submitting"
            @click="handleSubmit"
          >
            登录
          </el-button>
        </el-form>

        <p class="login-card__tip">如忘记密码，请联系其他管理员在用户管理中重置。</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.login-page {
  display: flex;
  min-height: 100vh;
  background: var(--app-bg);
}

.login-hero {
  position: relative;
  display: flex;
  flex: 0 0 46%;
  flex-direction: column;
  justify-content: space-between;
  max-width: 640px;
  padding: 40px 56px;
  color: #e2e8f0;
  background:
    radial-gradient(circle at 15% 15%, rgba(59, 130, 246, 0.35), transparent 42%),
    radial-gradient(circle at 90% 85%, rgba(37, 99, 235, 0.25), transparent 40%), #0f172a;
}

.login-hero__brand,
.login-card__mobile-brand {
  display: flex;
  gap: 10px;
  align-items: center;
  font-size: 15px;
  font-weight: 600;
}

.login-hero__logo {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  font-size: 13px;
  font-weight: 700;
  color: #fff;
  background: linear-gradient(135deg, #3b82f6, #1d4ed8);
  border-radius: 10px;
}

.login-hero__content {
  max-width: 420px;
  margin: 48px 0;
}

.login-hero__eyebrow {
  margin-bottom: 14px;
  font-size: 13px;
  font-weight: 500;
  color: #93c5fd;
  letter-spacing: 0.08em;
}

.login-hero h1 {
  font-size: 38px;
  font-weight: 700;
  line-height: 1.25;
  letter-spacing: -0.02em;
  color: #fff;
}

.login-hero__desc {
  margin-top: 18px;
  font-size: 14px;
  line-height: 1.8;
  color: #94a3b8;
}

.login-hero__points {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 0;
  margin: 28px 0 0;
  list-style: none;
}

.login-hero__points li {
  display: flex;
  gap: 10px;
  align-items: center;
  font-size: 14px;
  color: #cbd5e1;
}

.login-hero__points .el-icon {
  color: #60a5fa;
}

.login-hero__footer {
  font-size: 12px;
  color: #64748b;
}

.login-panel {
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: center;
  padding: 32px;
}

.login-card {
  width: 100%;
  max-width: 400px;
  padding: 36px;
  background: var(--app-surface);
  border: 1px solid var(--app-border);
  border-radius: 16px;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.06);
}

.login-card__mobile-brand {
  display: none;
  margin-bottom: 24px;
  color: var(--app-text);
}

.login-card__header {
  margin-bottom: 26px;
}

.login-card__header h2 {
  font-size: 24px;
  font-weight: 600;
  letter-spacing: -0.01em;
}

.login-card__header p {
  margin-top: 6px;
  font-size: 13px;
  color: var(--app-text-secondary);
}

.login-card__submit {
  width: 100%;
  margin-top: 6px;
}

.captcha-row {
  display: flex;
  gap: 10px;
  width: 100%;
}

.captcha-image {
  display: grid;
  flex: 0 0 120px;
  place-items: center;
  width: 120px;
  height: 40px;
  padding: 0;
  overflow: hidden;
  cursor: pointer;
  background: #f8fafc;
  border: 1px solid var(--app-border);
  border-radius: 6px;
}

.captcha-image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.login-card__tip {
  margin-top: 20px;
  font-size: 12px;
  line-height: 1.6;
  color: #94a3b8;
  text-align: center;
}

@media (max-width: 900px) {
  .login-hero {
    display: none;
  }

  .login-card__mobile-brand {
    display: flex;
  }

  .login-panel {
    padding: 20px;
  }

  .login-card {
    padding: 28px 24px;
  }
}
</style>
