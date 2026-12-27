<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { getErrorMessage } from '@/api/client'
import { createDepartment, updateDepartment } from '@/api/departments'
import type { Department, DepartmentOption } from '@/types/department'

const props = defineProps<{
  modelValue: boolean
  department: Department | null
  defaultParentId: number | null
  parentOptions: DepartmentOption[]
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
  parent_id: null as number | null,
  name: '',
  code: '',
  sort: 0,
  leader: '',
  phone: '',
  is_enabled: true,
  description: '',
})

const isEdit = computed(() => Boolean(props.department))
const selectableParents = computed(() =>
  props.parentOptions.filter((item) => item.id !== props.department?.id),
)

const rules: FormRules = {
  name: [{ required: true, message: '请输入部门名称', trigger: 'blur' }],
  code: [
    { required: true, message: '请输入部门编码', trigger: 'blur' },
    {
      pattern: /^[A-Za-z][A-Za-z0-9_-]{1,49}$/,
      message: '编码需以字母开头，可包含字母、数字、下划线和短横线，长度 2~50',
      trigger: 'blur',
    },
  ],
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    const target = props.department
    form.parent_id = target ? target.parent_id : props.defaultParentId
    form.name = target?.name ?? ''
    form.code = target?.code ?? ''
    form.sort = target?.sort ?? 0
    form.leader = target?.leader ?? ''
    form.phone = target?.phone ?? ''
    form.is_enabled = target?.is_enabled ?? true
    form.description = target?.description ?? ''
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
      parent_id: form.parent_id,
      name: form.name.trim(),
      code: form.code.trim(),
      sort: form.sort,
      leader: form.leader.trim() || null,
      phone: form.phone.trim() || null,
      is_enabled: form.is_enabled,
      description: form.description.trim() || null,
    }
    if (props.department) {
      await updateDepartment(props.department.id, payload)
      ElMessage.success('部门已更新')
    } else {
      await createDepartment(payload)
      ElMessage.success('部门已创建')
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
    :title="isEdit ? '编辑部门' : '新建部门'"
    width="560px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
      <el-form-item label="上级部门" prop="parent_id">
        <el-select v-model="form.parent_id" clearable placeholder="不选则为顶级部门">
          <el-option
            v-for="item in selectableParents"
            :key="item.id"
            :label="item.name"
            :value="item.id"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="部门名称" prop="name">
        <el-input v-model="form.name" maxlength="100" placeholder="如 研发中心" />
      </el-form-item>
      <el-form-item label="部门编码" prop="code">
        <el-input v-model="form.code" maxlength="50" placeholder="如 rd_center" />
      </el-form-item>
      <el-form-item label="排序" prop="sort">
        <el-input-number v-model="form.sort" :min="0" :max="999999" />
      </el-form-item>
      <el-form-item label="负责人" prop="leader">
        <el-input v-model="form.leader" maxlength="50" placeholder="可选" />
      </el-form-item>
      <el-form-item label="联系电话" prop="phone">
        <el-input v-model="form.phone" maxlength="30" placeholder="可选" />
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
