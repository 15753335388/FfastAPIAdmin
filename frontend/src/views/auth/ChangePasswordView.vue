<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { Lock } from '@element-plus/icons-vue'

import { changePassword } from '@/api/auth'
import { getErrorMessage } from '@/api/client'
import PageHeader from '@/components/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import { safeRedirect } from '@/utils/navigation'
import { validatePasswordStrength } from '@/utils/password'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const formRef = ref<FormInstance>()
const saving = ref(false)
const form = reactive({
  old_password: '',
  new_password: '',
  confirm_password: '',
})

const rules: FormRules = {
  old_password: [{ required: true, message: '请输入原密码', trigger: 'blur' }],
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback) => {
        const message = validatePasswordStrength(value)
        if (message) {
          callback(new Error(message))
          return
        }
        if (value === form.old_password) {
          callback(new Error('新密码不能与原密码相同'))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
  confirm_password: [
    { required: true, message: '请再次输入新密码', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback) => {
        if (value !== form.new_password) {
          callback(new Error('两次输入的新密码不一致'))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
}

async function handleSubmit(): Promise<void> {
  if (!formRef.value || saving.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  saving.value = true
  try {
    await changePassword({
      old_password: form.old_password,
      new_password: form.new_password,
    })
    // 改密后后端已使全部旧令牌失效，清理本地会话并要求使用新密码重新登录
    const redirect =
      typeof route.query.redirect === 'string' ? safeRedirect(route.query.redirect) : undefined
    auth.clearSession()
    ElMessage.success('密码已修改，请使用新密码重新登录')
    await router.replace({
      name: 'login',
      query: redirect ? { redirect } : undefined,
    })
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '修改密码失败'))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div>
    <PageHeader
      title="修改密码"
      description="更新当前账号的登录密码，修改后需使用新密码重新登录，其他已登录会话将自动失效。"
    />

    <section class="page-card change-password-card">
      <el-alert
        v-if="auth.user?.must_change_password"
        class="change-password-alert"
        type="warning"
        :closable="false"
        show-icon
        title="首次登录或密码已过期，请先修改密码后继续使用系统。"
      />

      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-position="top"
        size="large"
        @keyup.enter="handleSubmit"
      >
        <el-form-item label="原密码" prop="old_password">
          <el-input
            v-model="form.old_password"
            type="password"
            placeholder="请输入原密码"
            autocomplete="current-password"
            :prefix-icon="Lock"
            show-password
          />
        </el-form-item>

        <el-form-item label="新密码" prop="new_password">
          <el-input
            v-model="form.new_password"
            type="password"
            placeholder="8-128 位，含大小写字母、数字、特殊字符中的至少三种"
            autocomplete="new-password"
            :prefix-icon="Lock"
            show-password
          />
        </el-form-item>

        <el-form-item label="确认新密码" prop="confirm_password">
          <el-input
            v-model="form.confirm_password"
            type="password"
            placeholder="请再次输入新密码"
            autocomplete="new-password"
            :prefix-icon="Lock"
            show-password
          />
        </el-form-item>

        <el-button type="primary" :loading="saving" @click="handleSubmit">保存新密码</el-button>
      </el-form>
    </section>
  </div>
</template>

<style scoped>
.change-password-card {
  max-width: 520px;
}

.change-password-alert {
  margin-bottom: 20px;
}
</style>
