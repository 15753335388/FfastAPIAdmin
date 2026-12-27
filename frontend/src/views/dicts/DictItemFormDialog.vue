<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { getErrorMessage } from '@/api/client'
import { createDictItem, updateDictItem } from '@/api/dicts'
import type { DictItem, TagType } from '@/types/dict'

const props = defineProps<{
  modelValue: boolean
  typeId: number | null
  item: DictItem | null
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
  label: '',
  value: '',
  sort: 0,
  is_enabled: true,
  tag_type: '' as TagType | '',
  description: '',
})

const isEdit = computed(() => Boolean(props.item))
const tagOptions: { label: string; value: TagType }[] = [
  { label: '默认（蓝）', value: 'primary' },
  { label: '成功（绿）', value: 'success' },
  { label: '警告（橙）', value: 'warning' },
  { label: '危险（红）', value: 'danger' },
  { label: '信息（灰）', value: 'info' },
]

const rules: FormRules = {
  label: [{ required: true, message: '请输入显示标签', trigger: 'blur' }],
  value: [{ required: true, message: '请输入字典值', trigger: 'blur' }],
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    const target = props.item
    form.label = target?.label ?? ''
    form.value = target?.value ?? ''
    form.sort = target?.sort ?? 0
    form.is_enabled = target?.is_enabled ?? true
    form.tag_type = target?.tag_type ?? ''
    form.description = target?.description ?? ''
    void nextTick(() => formRef.value?.clearValidate())
  },
)

async function handleSubmit(): Promise<void> {
  if (!formRef.value || saving.value || !props.typeId) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  saving.value = true
  try {
    const payload = {
      label: form.label.trim(),
      value: form.value.trim(),
      sort: form.sort,
      is_enabled: form.is_enabled,
      tag_type: form.tag_type || null,
      description: form.description.trim() || null,
    }
    if (props.item) {
      await updateDictItem(props.typeId, props.item.id, payload)
      ElMessage.success('字典项已更新')
    } else {
      await createDictItem(props.typeId, payload)
      ElMessage.success('字典项已创建')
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
    :title="isEdit ? '编辑字典项' : '新建字典项'"
    width="520px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
      <el-form-item label="显示标签" prop="label">
        <el-input v-model="form.label" maxlength="100" placeholder="如 启用" />
      </el-form-item>
      <el-form-item label="字典值" prop="value">
        <el-input v-model="form.value" maxlength="100" placeholder="如 1" />
      </el-form-item>
      <el-form-item label="排序" prop="sort">
        <el-input-number v-model="form.sort" :min="0" :max="9999" />
      </el-form-item>
      <el-form-item label="标签颜色" prop="tag_type">
        <el-select v-model="form.tag_type" clearable placeholder="默认不设置">
          <el-option
            v-for="option in tagOptions"
            :key="option.value"
            :label="option.label"
            :value="option.value"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="启用状态" prop="is_enabled">
        <el-switch v-model="form.is_enabled" />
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
