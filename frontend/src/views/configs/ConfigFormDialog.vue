<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { getErrorMessage } from '@/api/client'
import { createConfig, updateConfig } from '@/api/configs'
import type { ConfigValueType, SystemConfig } from '@/types/config'

const props = defineProps<{
  modelValue: boolean
  config: SystemConfig | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  success: []
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const formRef = ref<FormInstance>()
const saving = ref(false)
const form = reactive({
  key: '',
  name: '',
  value: '',
  value_type: 'string' as ConfigValueType,
  group_name: 'general',
  description: '',
  is_public: false,
})

const isEdit = computed(() => Boolean(props.config))
const valueTypeOptions: { label: string; value: ConfigValueType }[] = [
  { label: '字符串', value: 'string' },
  { label: '数字', value: 'number' },
  { label: '布尔值', value: 'boolean' },
  { label: 'JSON', value: 'json' },
]

const rules = computed<FormRules>(() => ({
  key: [
    { required: true, message: '请输入配置键', trigger: 'blur' },
    {
      pattern: /^[a-z][a-z0-9_.-]{1,99}$/,
      message: '配置键需以小写字母开头，可包含小写字母、数字、点、下划线和短横线',
      trigger: 'blur',
    },
  ],
  name: [{ required: true, message: '请输入配置名称', trigger: 'blur' }],
  group_name: [{ required: true, message: '请输入分组', trigger: 'blur' }],
  value: [
    {
      validator: (_rule, value: string, callback) => {
        if (form.value_type !== 'string' && !value.trim()) {
          callback(new Error('请输入配置值'))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
}))

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    const target = props.config
    form.key = target?.key ?? ''
    form.name = target?.name ?? ''
    form.value = target?.value ?? ''
    form.value_type = target?.value_type ?? 'string'
    form.group_name = target?.group_name ?? 'general'
    form.description = target?.description ?? ''
    form.is_public = target?.is_public ?? false
    void nextTick(() => formRef.value?.clearValidate())
  },
)

watch(
  () => form.value_type,
  (type) => {
    if (type === 'boolean' && !['true', 'false'].includes(form.value)) {
      form.value = 'true'
    }
  },
)

async function handleSubmit(): Promise<void> {
  if (!formRef.value || saving.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  saving.value = true
  try {
    const payload = {
      name: form.name.trim(),
      value: form.value,
      value_type: form.value_type,
      group_name: form.group_name.trim(),
      description: form.description.trim() || null,
      is_public: form.is_public,
    }
    if (props.config) {
      await updateConfig(props.config.id, payload)
      ElMessage.success('配置已更新')
    } else {
      await createConfig({ ...payload, key: form.key.trim() })
      ElMessage.success('配置已创建')
    }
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
    :title="isEdit ? '编辑配置' : '新建配置'"
    width="560px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
      <el-form-item label="配置键" prop="key">
        <el-input
          v-model="form.key"
          :disabled="isEdit"
          maxlength="100"
          placeholder="如 site.name、feature.flag"
        />
      </el-form-item>
      <el-form-item label="配置名称" prop="name">
        <el-input v-model="form.name" maxlength="100" placeholder="请输入配置名称" />
      </el-form-item>
      <el-form-item label="值类型" prop="value_type">
        <el-select v-model="form.value_type">
          <el-option
            v-for="item in valueTypeOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="配置值" prop="value">
        <el-select v-if="form.value_type === 'boolean'" v-model="form.value">
          <el-option label="true" value="true" />
          <el-option label="false" value="false" />
        </el-select>
        <el-input
          v-else-if="form.value_type === 'json'"
          v-model="form.value"
          type="textarea"
          :rows="4"
          maxlength="1000"
          placeholder="请输入合法 JSON"
        />
        <el-input
          v-else
          v-model="form.value"
          maxlength="1000"
          :placeholder="form.value_type === 'number' ? '请输入数字' : '请输入配置值'"
        />
      </el-form-item>
      <el-form-item label="分组" prop="group_name">
        <el-input v-model="form.group_name" maxlength="50" placeholder="如 site、feature" />
      </el-form-item>
      <el-form-item label="公开配置" prop="is_public">
        <el-switch v-model="form.is_public" />
        <span class="form-tip">开启后任意登录用户可通过公开配置接口读取</span>
      </el-form-item>
      <el-form-item label="描述" prop="description">
        <el-input
          v-model="form.description"
          type="textarea"
          :rows="2"
          maxlength="255"
          placeholder="可选"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="handleSubmit">保存</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.form-tip {
  margin-left: 10px;
  font-size: 12px;
  color: var(--app-text-secondary);
}
</style>
