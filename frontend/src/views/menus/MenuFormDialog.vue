<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { getErrorMessage } from '@/api/client'
import { createMenu, updateMenu } from '@/api/menus'
import type { MenuNode, MenuType } from '@/types/menu'

const props = defineProps<{
  modelValue: boolean
  menu: MenuNode | null
  menuTree: MenuNode[]
  defaultParentId: number | null
  defaultType: MenuType | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  success: []
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

interface FlatMenu {
  id: number
  name: string
  type: MenuType
  depth: number
}

const formRef = ref<FormInstance>()
const saving = ref(false)
const form = reactive({
  parent_id: null as number | null,
  name: '',
  type: 'menu' as MenuType,
  path: '',
  component: '',
  permission_code: '',
  icon: '',
  sort: 0,
  is_enabled: true,
  is_visible: true,
  description: '',
})

const isEdit = computed(() => Boolean(props.menu))
const typeOptions: { label: string; value: MenuType }[] = [
  { label: '目录', value: 'dir' },
  { label: '菜单', value: 'menu' },
  { label: '按钮', value: 'button' },
]
const iconOptions = [
  'DataBoard',
  'Monitor',
  'OfficeBuilding',
  'UserFilled',
  'FolderOpened',
  'Document',
  'Setting',
  'Collection',
  'Menu',
  'Avatar',
  'Tickets',
  'Grid',
  'User',
  'Lock',
  'Bell',
  'Star',
]

function flattenMenus(nodes: MenuNode[], depth = 0, result: FlatMenu[] = []): FlatMenu[] {
  for (const node of nodes) {
    result.push({ id: node.id, name: node.name, type: node.type, depth })
    flattenMenus(node.children, depth + 1, result)
  }
  return result
}

function collectDescendantIds(node: MenuNode): Set<number> {
  const ids = new Set<number>()
  const walk = (children: MenuNode[]) => {
    for (const child of children) {
      ids.add(child.id)
      walk(child.children)
    }
  }
  walk(node.children)
  return ids
}

const flatMenus = computed(() => flattenMenus(props.menuTree))
const parentOptions = computed(() => {
  const requiredType = form.type === 'button' ? 'menu' : 'dir'
  const excluded = new Set<number>()
  if (props.menu) {
    excluded.add(props.menu.id)
    for (const id of collectDescendantIds(props.menu)) excluded.add(id)
  }
  return flatMenus.value
    .filter((item) => item.type === requiredType && !excluded.has(item.id))
    .map((item) => ({
      ...item,
      label: `${'　'.repeat(item.depth)}${item.name}`,
    }))
})

const rules = computed<FormRules>(() => ({
  name: [{ required: true, message: '请输入菜单名称', trigger: 'blur' }],
  parent_id: [
    {
      validator: (_rule, value: number | null, callback) => {
        if (form.type === 'button' && !value) {
          callback(new Error('按钮必须挂在菜单下'))
          return
        }
        callback()
      },
      trigger: 'change',
    },
  ],
  path: [
    {
      validator: (_rule, value: string, callback) => {
        if (form.type === 'button') {
          callback()
          return
        }
        const trimmed = value.trim()
        if (!trimmed) {
          callback(new Error('请输入路由路径'))
          return
        }
        if (!/^\/[A-Za-z0-9_/-]{1,199}$/.test(trimmed)) {
          callback(new Error('路径需以 / 开头，可包含字母、数字、下划线、短横线和斜杠'))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
  component: [
    {
      validator: (_rule, value: string, callback) => {
        if (form.type !== 'menu') {
          callback()
          return
        }
        const trimmed = value.trim()
        if (!trimmed) {
          callback(new Error('请输入视图组件路径'))
          return
        }
        if (!/^[A-Za-z0-9_/-]{1,100}$/.test(trimmed)) {
          callback(new Error('组件路径示例：users/UsersView'))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
  permission_code: [
    {
      validator: (_rule, value: string, callback) => {
        const trimmed = value.trim()
        if (form.type === 'button' && !trimmed) {
          callback(new Error('按钮必须关联权限码'))
          return
        }
        if (trimmed && !/^[a-z][a-z0-9_:-]{1,99}$/.test(trimmed)) {
          callback(new Error('权限码示例：user:list'))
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
    const target = props.menu
    form.parent_id = target ? target.parent_id : props.defaultParentId
    form.type = target ? target.type : (props.defaultType ?? 'menu')
    form.name = target?.name ?? ''
    form.path = target?.path ?? ''
    form.component = target?.component ?? ''
    form.permission_code = target?.permission_code ?? ''
    form.icon = target?.icon ?? ''
    form.sort = target?.sort ?? 0
    form.is_enabled = target?.is_enabled ?? true
    form.is_visible = target?.is_visible ?? true
    form.description = target?.description ?? ''
    void nextTick(() => formRef.value?.clearValidate())
  },
)

watch(
  () => form.type,
  (type) => {
    if (type === 'button') {
      form.path = ''
      form.component = ''
    } else if (type === 'dir') {
      form.component = ''
    }
    if (form.parent_id && !parentOptions.value.some((item) => item.id === form.parent_id)) {
      form.parent_id = null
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
      parent_id: form.parent_id,
      name: form.name.trim(),
      type: form.type,
      path: form.type === 'button' ? null : form.path.trim(),
      component: form.type === 'menu' ? form.component.trim() : null,
      permission_code: form.permission_code.trim() || null,
      icon: form.icon.trim() || null,
      sort: form.sort,
      is_enabled: form.is_enabled,
      is_visible: form.is_visible,
      description: form.description.trim() || null,
    }
    if (props.menu) {
      await updateMenu(props.menu.id, payload)
      ElMessage.success('菜单已更新')
    } else {
      await createMenu(payload)
      ElMessage.success('菜单已创建')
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
    :title="isEdit ? '编辑菜单' : '新建菜单'"
    width="580px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-form ref="formRef" :model="form" :rules="rules" label-width="96px">
      <el-form-item label="菜单类型" prop="type">
        <el-radio-group v-model="form.type">
          <el-radio-button v-for="item in typeOptions" :key="item.value" :value="item.value">
            {{ item.label }}
          </el-radio-button>
        </el-radio-group>
      </el-form-item>
      <el-form-item label="上级菜单" prop="parent_id">
        <el-select v-model="form.parent_id" clearable placeholder="不选则为顶级菜单">
          <el-option
            v-for="item in parentOptions"
            :key="item.id"
            :label="item.label"
            :value="item.id"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="菜单名称" prop="name">
        <el-input v-model="form.name" maxlength="50" placeholder="如 用户管理" />
      </el-form-item>
      <template v-if="form.type !== 'button'">
        <el-form-item label="路由路径" prop="path">
          <el-input v-model="form.path" maxlength="200" placeholder="如 /users" />
        </el-form-item>
      </template>
      <template v-if="form.type === 'menu'">
        <el-form-item label="视图组件" prop="component">
          <el-input
            v-model="form.component"
            maxlength="100"
            placeholder="如 users/UsersView（对应 views/users/UsersView.vue）"
          />
        </el-form-item>
      </template>
      <el-form-item label="权限码" prop="permission_code">
        <el-input
          v-model="form.permission_code"
          maxlength="100"
          :placeholder="form.type === 'button' ? '必填，如 user:create' : '可选，如 user:list'"
        />
      </el-form-item>
      <template v-if="form.type !== 'button'">
        <el-form-item label="图标" prop="icon">
          <el-select
            v-model="form.icon"
            filterable
            allow-create
            default-first-option
            clearable
            placeholder="选择或输入 Element Plus 图标名"
          >
            <el-option v-for="name in iconOptions" :key="name" :label="name" :value="name" />
          </el-select>
        </el-form-item>
        <el-form-item label="排序" prop="sort">
          <el-input-number v-model="form.sort" :min="0" :max="999999" />
        </el-form-item>
        <el-form-item label="侧边栏显示" prop="is_visible">
          <el-switch v-model="form.is_visible" />
        </el-form-item>
      </template>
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
