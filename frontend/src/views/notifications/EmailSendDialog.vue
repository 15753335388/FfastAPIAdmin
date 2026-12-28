<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { getErrorMessage } from '@/api/client'
import { sendEmail } from '@/api/emails'

const MAX_RECIPIENTS = 50
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

const props = defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  success: []
}>()

const formRef = ref<FormInstance>()
const saving = ref(false)
const recipientError = ref('')

const form = reactive({
  recipients: [] as string[],
  subject: '',
  content: '',
})

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const rules: FormRules = {
  subject: [
    { required: true, message: '请输入邮件主题', trigger: 'blur' },
    { max: 100, message: '主题最多 100 个字符', trigger: 'blur' },
  ],
  content: [
    { required: true, message: '请输入邮件正文', trigger: 'blur' },
    { max: 5000, message: '正文最多 5000 个字符', trigger: 'blur' },
  ],
}

function resetForm(): void {
  form.recipients = []
  form.subject = ''
  form.content = ''
  recipientError.value = ''
  nextTick(() => formRef.value?.clearValidate())
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) resetForm()
  },
)

watch(
  () => form.recipients,
  () => {
    recipientError.value = ''
  },
  { deep: true },
)

function normalizeRecipients(): string[] {
  const seen = new Set<string>()
  const result: string[] = []
  for (const raw of form.recipients) {
    const text = String(raw).trim()
    if (!text) continue
    const key = text.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    result.push(text)
  }
  return result
}

async function handleSubmit(): Promise<void> {
  if (!formRef.value || saving.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  const recipients = normalizeRecipients()
  if (recipients.length === 0) {
    recipientError.value = '请至少添加一个收件人邮箱'
    return
  }
  if (recipients.length > MAX_RECIPIENTS) {
    recipientError.value = `收件人邮箱最多 ${MAX_RECIPIENTS} 个`
    return
  }
  const invalid = recipients.find((item) => !EMAIL_PATTERN.test(item))
  if (invalid) {
    recipientError.value = `邮箱格式不正确：${invalid}`
    return
  }

  saving.value = true
  try {
    const result = await sendEmail({
      to: recipients,
      subject: form.subject.trim(),
      content: form.content.trim(),
    })
    ElMessage.success(`已创建 ${result.task_count} 个邮件发送任务，可在任务管理中查看结果`)
    emit('success')
    visible.value = false
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '发送邮件失败'))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="visible"
    title="发送邮件"
    width="600px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="92px">
      <el-form-item label="收件人" :error="recipientError">
        <el-select
          v-model="form.recipients"
          multiple
          filterable
          allow-create
          default-first-option
          :reserve-keyword="false"
          placeholder="输入邮箱地址后按回车添加，最多 50 个"
          class="full-width"
        />
        <p class="dialog-hint">可直接填写任意邮箱地址，无需是系统用户；回车添加多个收件人。</p>
      </el-form-item>

      <el-form-item label="主题" prop="subject">
        <el-input v-model="form.subject" maxlength="100" placeholder="邮件主题" show-word-limit />
      </el-form-item>

      <el-form-item label="正文" prop="content">
        <el-input
          v-model="form.content"
          type="textarea"
          :rows="6"
          maxlength="5000"
          placeholder="邮件正文（纯文本）"
          show-word-limit
        />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="handleSubmit">发送邮件</el-button>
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
