<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { getErrorMessage } from '@/api/client'
import { createDictType, updateDictType } from '@/api/dicts'
import type { DictType } from '@/types/dict'

const props = defineProps<{
  modelValue: boolean
  dictType: DictType | null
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
  name: '',
  code: '',
  description: '',
  is_enabled: true,
})

const isEdit = computed(() => Boolean(props.dictType))

const rules: FormRules = {
  name: [{ required: true, message: '请输入字典名称', trigger: 'blur' }],
  code: [
    { required: true, message: '请输入字典编码', trigger: 'blur' },
    {
      pattern: /^[a-z][a-z0-9_:-]{1,49}$/,
      message: '编码需以小写字母开头，可包含小写字母、数字、下划线、冒号和短横线',
      trigger: 'blur',
    },
  ],
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    const target = props.dictType
    form.name = target?.name ?? ''
    form.code = target?.code ?? ''
    form.description = target?.description ?? ''
    form.is_enabled = target?.is_enabled ?? true
    void nextTick(() => formRef.value?.clearValidate())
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
      code: form.code.trim(),
      description: form.description.trim() || null,
      is_enabled: form.is_enabled,
    }
    if (props.dictType) {
      await updateDictType(props.dictType.id, payload)
      ElMessage.success('字典类型已更新')
    } else {
      await createDictType(payload)
      ElMessage.success('字典类型已创建')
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
    :title="isEdit ? '编辑字典类型' : '新建字典类型'"
    width="520px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
      <el-form-item label="字典名称" prop="name">
        <el-input v-model="form.name" maxlength="100" placeholder="如 用户状态" />
      </el-form-item>
      <el-form-item label="字典编码" prop="code">
        <el-input v-model="form.code" maxlength="100" placeholder="如 user_status" />
      </el-form-item>
      <el-form-item label="启用状态" prop="is_enabled">
        <el-switch v-model="form.is_enabled" />
      </el-form-item>
      <el-form-item label="描述" prop="description">
        <el-input
          v-model="form.description"
          type="textarea"
          :rows="3"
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
