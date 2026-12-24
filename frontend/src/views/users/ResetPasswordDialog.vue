<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { getErrorMessage } from '@/api/client'
import { resetUserPassword } from '@/api/users'
import type { User } from '@/types/user'

const props = defineProps<{
  modelValue: boolean
  user: User | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  success: []
}>()

const formRef = ref<FormInstance>()
const saving = ref(false)
const confirmError = ref('')

const form = reactive({
  new_password: '',
  confirm_password: '',
})

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const rules: FormRules = {
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 8, max: 128, message: '密码长度需为 8~128 位', trigger: 'blur' },
  ],
  confirm_password: [{ required: true, message: '请再次输入新密码', trigger: 'blur' }],
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    form.new_password = ''
    form.confirm_password = ''
    confirmError.value = ''
    nextTick(() => formRef.value?.clearValidate())
  },
)

watch(
  () => form.confirm_password,
  () => {
    confirmError.value = ''
  },
)

async function handleSubmit(): Promise<void> {
  if (!formRef.value || saving.value || !props.user) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  if (form.new_password !== form.confirm_password) {
    confirmError.value = '两次输入的密码不一致'
    return
  }

  saving.value = true
  try {
    await resetUserPassword(props.user.id, { new_password: form.new_password })
    ElMessage.success('密码已重置，请通知用户使用新密码登录')
    emit('success')
    visible.value = false
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="visible"
    title="重置密码"
    width="460px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-alert
      v-if="user"
      class="reset-tip"
      type="warning"
      :closable="false"
      show-icon
      :title="`即将重置用户「${user.nickname || user.username}」的登录密码`"
      description="已签发的访问令牌不会立即失效，最长在有效期内仍可使用。"
    />

    <el-form ref="formRef" :model="form" :rules="rules" label-width="96px">
      <el-form-item label="新密码" prop="new_password">
        <el-input
          v-model="form.new_password"
          type="password"
          placeholder="8~128 位"
          autocomplete="new-password"
          show-password
        />
      </el-form-item>

      <el-form-item label="确认密码" prop="confirm_password" :error="confirmError">
        <el-input
          v-model="form.confirm_password"
          type="password"
          placeholder="再次输入新密码"
          autocomplete="new-password"
          show-password
          @keyup.enter="handleSubmit"
        />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="handleSubmit">确认重置</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.reset-tip {
  margin-bottom: 18px;
}
</style>
