<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { getErrorMessage } from '@/api/client'
import { createRole, updateRole } from '@/api/roles'
import type { Permission } from '@/types/permission'
import type { Role, RoleCreatePayload, RoleDataScope, RoleUpdatePayload } from '@/types/role'
import { DATA_SCOPE_OPTIONS } from '@/utils/data-scope'
import { groupPermissions } from '@/utils/permission'

const props = defineProps<{
  modelValue: boolean
  role: Role | null
  permissions: Permission[]
  permissionsAvailable: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  success: []
}>()

const formRef = ref<FormInstance>()
const saving = ref(false)

interface RoleForm {
  name: string
  code: string
  description: string
  permission_ids: number[]
  data_scope: RoleDataScope
}

const form = reactive<RoleForm>({
  name: '',
  code: '',
  description: '',
  permission_ids: [],
  data_scope: 'self',
})

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const isEdit = computed(() => props.role !== null)
const isBuiltin = computed(() => props.role?.is_builtin ?? false)
const title = computed(() => (isEdit.value ? '编辑角色' : '创建角色'))
const groupedPermissions = computed(() => groupPermissions(props.permissions))

const rules: FormRules = {
  name: [
    { required: true, message: '请输入角色名称', trigger: 'blur' },
    { max: 50, message: '角色名称不能超过 50 个字符', trigger: 'blur' },
  ],
  code: [
    { required: true, message: '请输入角色编码', trigger: 'blur' },
    {
      pattern: /^[a-z][a-z0-9_:-]{1,49}$/,
      message: '编码以小写字母开头，可包含小写字母、数字及 _ : -，长度 2~50',
      trigger: 'blur',
    },
  ],
  description: [{ max: 255, message: '描述不能超过 255 个字符', trigger: 'blur' }],
}

function fillForm(): void {
  if (props.role) {
    form.name = props.role.name
    form.code = props.role.code
    form.description = props.role.description ?? ''
    form.permission_ids = props.role.permissions.map((permission) => permission.id)
    form.data_scope = props.role.data_scope
  } else {
    form.name = ''
    form.code = ''
    form.description = ''
    form.permission_ids = []
    form.data_scope = 'self'
  }
  nextTick(() => formRef.value?.clearValidate())
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) fillForm()
  },
)

async function handleSubmit(): Promise<void> {
  if (!formRef.value || saving.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  const base = {
    name: form.name.trim(),
    description: form.description.trim() || null,
    data_scope: form.data_scope,
  }
  const permissionPart = props.permissionsAvailable
    ? { permission_ids: [...form.permission_ids] }
    : {}

  saving.value = true
  try {
    if (props.role) {
      const payload: RoleUpdatePayload = {
        ...base,
        ...permissionPart,
        // 内置角色编码不可修改，不提交该字段，避免无意义触发后端校验
        ...(isBuiltin.value ? {} : { code: form.code.trim() }),
      }
      await updateRole(props.role.id, payload)
      ElMessage.success('角色已更新')
    } else {
      const payload: RoleCreatePayload = {
        ...base,
        code: form.code.trim(),
        ...permissionPart,
      }
      await createRole(payload)
      ElMessage.success('角色已创建')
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
    :title="title"
    width="640px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="92px">
      <el-form-item label="角色名称" prop="name">
        <el-input v-model="form.name" placeholder="例如：用户管理员" maxlength="50" />
      </el-form-item>

      <el-form-item label="角色编码" prop="code">
        <el-input
          v-model="form.code"
          :disabled="isBuiltin"
          placeholder="例如：user_manager"
          maxlength="50"
          autocomplete="off"
        />
        <span v-if="isBuiltin" class="field-hint">内置角色编码不可修改</span>
      </el-form-item>

      <el-form-item label="数据权限" prop="data_scope">
        <el-select v-model="form.data_scope" :disabled="isBuiltin">
          <el-option
            v-for="item in DATA_SCOPE_OPTIONS"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="描述" prop="description">
        <el-input
          v-model="form.description"
          type="textarea"
          :rows="2"
          maxlength="255"
          show-word-limit
          placeholder="这个角色负责什么？可选"
        />
      </el-form-item>

      <el-form-item label="权限">
        <div class="permission-block">
          <el-alert
            v-if="!permissionsAvailable"
            type="warning"
            :closable="false"
            show-icon
            title="缺少 permission:list 权限，无法加载或修改权限集合"
          />

          <el-checkbox-group
            v-else-if="groupedPermissions.length"
            v-model="form.permission_ids"
            class="permission-groups"
          >
            <section
              v-for="group in groupedPermissions"
              :key="group.resource"
              class="permission-group"
            >
              <h4 class="permission-group__title">{{ group.label }}</h4>
              <div class="permission-group__items">
                <el-checkbox
                  v-for="permission in group.items"
                  :key="permission.id"
                  :value="permission.id"
                  class="permission-item"
                >
                  <span class="permission-item__name">{{ permission.name }}</span>
                  <code class="permission-item__code">{{ permission.code }}</code>
                </el-checkbox>
              </div>
            </section>
          </el-checkbox-group>

          <span v-else class="muted-text">暂无可分配的权限项，请先执行后端种子脚本</span>

          <div v-if="permissionsAvailable" class="current-hint">
            <span class="muted-text">已选择 {{ form.permission_ids.length }} 项权限</span>
          </div>
        </div>
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="handleSubmit">保存</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.permission-block {
  width: 100%;
}

.field-hint {
  margin-top: 4px;
  font-size: 12px;
  color: var(--app-text-secondary);
}

.permission-groups {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 100%;
  max-height: 300px;
  padding-right: 4px;
  overflow-y: auto;
}

.permission-group {
  padding: 12px 14px;
  background: #f8fafc;
  border: 1px solid var(--app-border);
  border-radius: 10px;
}

.permission-group__title {
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 600;
  color: #475569;
}

.permission-group__items {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px 12px;
}

.permission-item {
  height: auto;
  margin-right: 0;
}

.permission-item :deep(.el-checkbox__label) {
  display: flex;
  flex-direction: column;
  gap: 1px;
  align-items: flex-start;
  line-height: 1.4;
}

.permission-item__name {
  font-size: 13px;
  color: var(--app-text);
}

.permission-item__code {
  font-size: 11px;
  color: #94a3b8;
}

.current-hint {
  margin-top: 8px;
}

@media (max-width: 600px) {
  .permission-group__items {
    grid-template-columns: 1fr;
  }
}
</style>
