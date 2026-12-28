<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'

import { getErrorMessage } from '@/api/client'
import { deleteDictItem, getDictType } from '@/api/dicts'
import { useAuthStore } from '@/stores/auth'
import type { DictItem, DictType } from '@/types/dict'
import DictItemFormDialog from '@/views/dicts/DictItemFormDialog.vue'

const props = defineProps<{
  modelValue: boolean
  typeId: number | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  changed: []
}>()

const auth = useAuthStore()
const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const loading = ref(false)
const dictType = ref<DictType | null>(null)
const formVisible = ref(false)
const editingItem = ref<DictItem | null>(null)

const canCreate = computed(() => auth.hasPermission('dict:create'))
const canUpdate = computed(() => auth.hasPermission('dict:update'))
const canDelete = computed(() => auth.hasPermission('dict:delete'))
const items = computed(() =>
  [...(dictType.value?.items ?? [])].sort((a, b) => a.sort - b.sort || a.id - b.id),
)

async function loadDetail(): Promise<void> {
  if (!props.typeId) return
  loading.value = true
  try {
    dictType.value = await getDictType(props.typeId)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载字典项失败'))
  } finally {
    loading.value = false
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      dictType.value = null
      void loadDetail()
    }
  },
)

function openCreate(): void {
  editingItem.value = null
  formVisible.value = true
}

function openEdit(item: DictItem): void {
  editingItem.value = item
  formVisible.value = true
}

async function handleDelete(item: DictItem): Promise<void> {
  if (!props.typeId) return
  try {
    await ElMessageBox.confirm(
      `确定删除字典项「${item.label}（${item.value}）」吗？`,
      '删除字典项',
      {
        type: 'warning',
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }

  try {
    await deleteDictItem(props.typeId, item.id)
    ElMessage.success('字典项已删除')
    await loadDetail()
    emit('changed')
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  }
}

async function handleSaved(): Promise<void> {
  await loadDetail()
  emit('changed')
}
</script>

<template>
  <el-drawer
    v-model="visible"
    :title="dictType ? `字典项 - ${dictType.name}` : '字典项'"
    size="760px"
  >
    <div class="drawer-toolbar">
      <div class="muted-text">
        <template v-if="dictType">编码：{{ dictType.code }}</template>
      </div>
      <div>
        <el-button :icon="Refresh" :loading="loading" @click="loadDetail">刷新</el-button>
        <el-button v-if="canCreate" type="primary" :icon="Plus" @click="openCreate">
          新增字典项
        </el-button>
      </div>
    </div>

    <el-table v-loading="loading" :data="items" row-key="id" stripe>
      <el-table-column prop="label" label="显示标签" min-width="120" show-overflow-tooltip />
      <el-table-column prop="value" label="字典值" min-width="100" show-overflow-tooltip />
      <el-table-column prop="sort" label="排序" width="70" />
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <el-tag :type="row.is_enabled ? 'success' : 'info'" size="small" effect="plain">
            {{ row.is_enabled ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="标签颜色" width="100">
        <template #default="{ row }">
          <el-tag v-if="row.tag_type" :type="row.tag_type" size="small">
            {{ row.tag_type }}
          </el-tag>
          <span v-else class="muted-text">-</span>
        </template>
      </el-table-column>
      <el-table-column prop="description" label="描述" min-width="140" show-overflow-tooltip />
      <el-table-column v-if="canUpdate || canDelete" label="操作" width="120" fixed="right">
        <template #default="{ row }">
          <el-button v-if="canUpdate" link type="primary" size="small" @click="openEdit(row)">
            编辑
          </el-button>
          <el-button v-if="canDelete" link type="danger" size="small" @click="handleDelete(row)">
            删除
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <DictItemFormDialog
      v-model="formVisible"
      :type-id="typeId"
      :item="editingItem"
      @success="handleSaved"
    />
  </el-drawer>
</template>

<style scoped>
.drawer-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}
</style>
