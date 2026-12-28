<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { getErrorMessage } from '@/api/client'
import { sendNotification } from '@/api/notifications'
import { listUsers } from '@/api/users'
import { useAuthStore } from '@/stores/auth'
import type { NotificationLevel } from '@/types/notification'
import type { User } from '@/types/user'

const props = defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  success: []
}>()

const auth = useAuthStore()

const formRef = ref<FormInstance>()
const saving = ref(false)
const userLoading = ref(false)
const userOptions = ref<User[]>([])

const form = reactive({
  title: '',
  content: '',
  level: 'info' as NotificationLevel,
  target_type: 'all' as 'all' | 'users',
  user_ids: [] as number[],
  also_email: false,
})

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const canListUsers = computed(() => auth.hasPermission('user:list'))

const rules: FormRules = {
  title: [
    { required: true, message: '请输入通知标题', trigger: 'blur' },
    { max: 100, message: '标题最多 100 个字符', trigger: 'blur' },
  ],
  content: [
    { required: true, message: '请输入通知内容', trigger: 'blur' },
    { max: 2000, message: '内容最多 2000 个字符', trigger: 'blur' },
  ],
}

function resetForm(): void {
  form.title = ''
  form.content = ''
  form.level = 'info'
  form.target_type = 'all'
  form.user_ids = []
  form.also_email = false
  userOptions.value = []
  nextTick(() => formRef.value?.clearValidate())
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    resetForm()
    if (canListUsers.value) {
      void searchUsers('')
    }
  },
)

watch(
  () => form.target_type,
  (target) => {
    if (target === 'all') {
      form.user_ids = []
    }
    nextTick(() => formRef.value?.clearValidate('user_ids'))
  },
)

async function searchUsers(keyword: string): Promise<void> {
  if (!canListUsers.value) return
  userLoading.value = true
  try {
    const page = await listUsers({ page: 1, page_size: 20, keyword: keyword || undefined })
    userOptions.value = page.items
  } catch {
    // 下拉加载失败不打断弹窗，用户可重新输入触发搜索
  } finally {
    userLoading.value = false
  }
}

function userLabel(user: User): string {
  const name = user.nickname ? `${user.nickname}（${user.username}）` : user.username
  return user.email ? `${name} · ${user.email}` : name
}

async function handleSubmit(): Promise<void> {
  if (!formRef.value || saving.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  if (form.target_type === 'users' && form.user_ids.length === 0) {
    ElMessage.warning('请选择接收通知的用户')
    return
  }

  saving.value = true
  try {
    const result = await sendNotification({
      title: form.title.trim(),
      content: form.content.trim(),
      level: form.level,
      target_type: form.target_type,
      user_ids: form.target_type === 'users' ? form.user_ids : [],
      also_email: form.also_email,
    })
    const emailText =
      result.email_task_count > 0 ? `，同时创建 ${result.email_task_count} 个邮件任务` : ''
    ElMessage.success(`已发送 ${result.notification_count} 条通知${emailText}`)
    emit('success')
    visible.value = false
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '发送通知失败'))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="visible"
    title="发送通知"
    width="560px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="92px">
      <el-form-item label="标题" prop="title">
        <el-input v-model="form.title" maxlength="100" placeholder="通知标题" show-word-limit />
      </el-form-item>

      <el-form-item label="内容" prop="content">
        <el-input
          v-model="form.content"
          type="textarea"
          :rows="4"
          maxlength="2000"
          placeholder="通知内容"
          show-word-limit
        />
      </el-form-item>

      <el-form-item label="级别" prop="level">
        <el-radio-group v-model="form.level">
          <el-radio-button value="info">信息</el-radio-button>
          <el-radio-button value="success">成功</el-radio-button>
          <el-radio-button value="warning">提醒</el-radio-button>
          <el-radio-button value="error">错误</el-radio-button>
        </el-radio-group>
      </el-form-item>

      <el-form-item label="接收对象" prop="target_type">
        <el-radio-group v-model="form.target_type">
          <el-radio value="all">全部启用用户</el-radio>
          <el-radio value="users" :disabled="!canListUsers">指定用户</el-radio>
        </el-radio-group>
        <p v-if="!canListUsers" class="dialog-hint">
          当前账号没有 user:list 权限，只能发送给全部用户。
        </p>
      </el-form-item>

      <el-form-item v-if="form.target_type === 'users'" label="接收用户" prop="user_ids">
        <el-select
          v-model="form.user_ids"
          multiple
          filterable
          remote
          reserve-keyword
          :loading="userLoading"
          :remote-method="searchUsers"
          placeholder="输入用户名或昵称搜索"
          class="full-width"
        >
          <el-option
            v-for="user in userOptions"
            :key="user.id"
            :label="userLabel(user)"
            :value="user.id"
          />
        </el-select>
      </el-form-item>

      <el-form-item label="邮件通知">
        <el-checkbox v-model="form.also_email">同时通过邮件发送</el-checkbox>
        <p class="dialog-hint">邮件将异步发送给有邮箱的收件人，可在任务管理中查看结果。</p>
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="handleSubmit">发送</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.full-width {
  width: 100%;
}

.dialog-hint {
  width: 100%;
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--app-text-secondary);
}
</style>
