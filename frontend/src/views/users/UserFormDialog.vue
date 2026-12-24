<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { getErrorMessage } from '@/api/client'
import { createUser, updateUser } from '@/api/users'
import { useAuthStore } from '@/stores/auth'
import type { RoleBrief } from '@/types/role'
import type { User, UserCreatePayload, UserUpdatePayload } from '@/types/user'

const props = defineProps<{
  modelValue: boolean
  mode: 'create' | 'edit'
  user: User | null
  roles: RoleBrief[]
  rolesAvailable: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  success: []
}>()

const auth = useAuthStore()
const formRef = ref<FormInstance>()
const saving = ref(false)

interface UserForm {
  username: string
  password: string
  nickname: string
  email: string
  role_ids: number[]
  is_active: boolean
  is_superuser: boolean
}

const form = reactive<UserForm>({
  username: '',
  password: '',
  nickname: '',
  email: '',
  role_ids: [],
  is_active: true,
  is_superuser: false,
})

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const isEdit = computed(() => props.mode === 'edit')
const title = computed(() => (isEdit.value ? '编辑用户' : '创建用户'))
const editingSelf = computed(() => isEdit.value && props.user?.id === auth.user?.id)
const canEditRoleBinding = computed(
  () => props.rolesAvailable && !(editingSelf.value && !auth.isSuperuser),
)
const canSetSuperuser = computed(() => auth.isSuperuser)

const rules = computed<FormRules>(() => ({
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    {
      pattern: /^[A-Za-z][A-Za-z0-9_.-]{2,49}$/,
      message: '用户名以字母开头，可包含字母、数字、下划线、点和短横线，长度 3~50',
      trigger: 'blur',
    },
  ],
  password: isEdit.value
    ? []
    : [
        { required: true, message: '请输入初始密码', trigger: 'blur' },
        { min: 8, max: 128, message: '密码长度需为 8~128 位', trigger: 'blur' },
      ],
  nickname: [{ max: 50, message: '昵称不能超过 50 个字符', trigger: 'blur' }],
  email: [{ type: 'email', message: '请输入正确的邮箱地址', trigger: 'blur' }],
}))

function fillForm(): void {
  if (isEdit.value && props.user) {
    form.username = props.user.username
    form.password = ''
    form.nickname = props.user.nickname ?? ''
    form.email = props.user.email ?? ''
    form.role_ids = props.user.roles.map((role) => role.id)
    form.is_active = props.user.is_active
    form.is_superuser = props.user.is_superuser
  } else {
    form.username = ''
    form.password = ''
    form.nickname = ''
    form.email = ''
    form.role_ids = []
    form.is_active = true
    form.is_superuser = false
  }
  nextTick(() => formRef.value?.clearValidate())
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) fillForm()
  },
)

function buildRolePayload(): { role_ids?: number[] } {
  if (!canEditRoleBinding.value) return {}
  return { role_ids: [...form.role_ids] }
}

async function handleSubmit(): Promise<void> {
  if (!formRef.value || saving.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  saving.value = true
  try {
    const common = {
      username: form.username.trim(),
      nickname: form.nickname.trim() || null,
      email: form.email.trim() || null,
      is_active: form.is_active,
      ...buildRolePayload(),
      ...(canSetSuperuser.value ? { is_superuser: form.is_superuser } : {}),
    }

    if (isEdit.value) {
      if (!props.user) return
      const payload: UserUpdatePayload = common
      await updateUser(props.user.id, payload)
      ElMessage.success('用户已更新')
    } else {
      const payload: UserCreatePayload = {
        ...common,
        password: form.password,
      }
      await createUser(payload)
      ElMessage.success('用户已创建')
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
    width="580px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="92px">
      <el-form-item label="用户名" prop="username">
        <el-input
          v-model="form.username"
          placeholder="字母开头，3~50 位"
          autocomplete="off"
          maxlength="50"
        />
      </el-form-item>

      <el-form-item v-if="!isEdit" label="初始密码" prop="password">
        <el-input
          v-model="form.password"
          type="password"
          placeholder="至少 8 位"
          autocomplete="new-password"
          show-password
        />
      </el-form-item>

      <el-form-item label="昵称" prop="nickname">
        <el-input v-model="form.nickname" placeholder="可选" maxlength="50" />
      </el-form-item>

      <el-form-item label="邮箱" prop="email">
        <el-input v-model="form.email" placeholder="可选，用于联系或识别" autocomplete="off" />
      </el-form-item>

      <el-form-item label="角色">
        <div class="form-block">
          <el-select
            v-if="canEditRoleBinding"
            v-model="form.role_ids"
            placeholder="选择角色（可多选）"
            multiple
            filterable
            collapse-tags
            collapse-tags-tooltip
            clearable
            class="full-width"
          >
            <el-option
              v-for="role in roles"
              :key="role.id"
              :label="`${role.name}（${role.code}）`"
              :value="role.id"
            />
          </el-select>

          <el-alert
            v-else-if="!rolesAvailable"
            type="warning"
            :closable="false"
            show-icon
            title="缺少 role:list 权限，无法加载或修改角色绑定"
          />
          <el-alert v-else type="info" :closable="false" show-icon title="不能修改自己的角色" />

          <div v-if="isEdit && user?.roles.length" class="current-roles">
            <span class="muted-text">当前角色：</span>
            <el-tag v-for="role in user.roles" :key="role.id" size="small" effect="plain">
              {{ role.name }}
            </el-tag>
          </div>
        </div>
      </el-form-item>

      <el-form-item label="账号状态">
        <div class="form-block">
          <el-switch
            v-model="form.is_active"
            :disabled="editingSelf"
            active-text="启用"
            inactive-text="停用"
          />
          <span v-if="editingSelf" class="muted-text">不能停用当前登录账号</span>
        </div>
      </el-form-item>

      <el-form-item v-if="canSetSuperuser" label="超级管理员">
        <div class="form-block">
          <el-switch v-model="form.is_superuser" active-text="是" inactive-text="否" />
          <span class="muted-text">超级管理员不受权限码限制，请谨慎授予</span>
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
.form-block {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
}

.full-width {
  width: 100%;
}

.current-roles {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}
</style>
