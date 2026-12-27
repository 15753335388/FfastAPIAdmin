<script setup lang="ts">
import { computed, type Component } from 'vue'
import * as ElementPlusIcons from '@element-plus/icons-vue'
import { Menu as DefaultIcon } from '@element-plus/icons-vue'

import type { MenuNode } from '@/types/menu'

const props = defineProps<{ item: MenuNode }>()

const iconMap = ElementPlusIcons as unknown as Record<string, Component>
const icon = computed(() => {
  if (props.item.icon && iconMap[props.item.icon]) return iconMap[props.item.icon]
  return DefaultIcon
})
const visibleChildren = computed(() =>
  props.item.children.filter((child) => child.type !== 'button' && child.is_visible),
)
const isGroup = computed(() => props.item.type === 'dir' && visibleChildren.value.length > 0)
</script>

<template>
  <el-sub-menu v-if="isGroup" :index="item.path || `dir-${item.id}`">
    <template #title>
      <el-icon><component :is="icon" /></el-icon>
      <span>{{ item.name }}</span>
    </template>
    <SidebarMenuItem v-for="child in visibleChildren" :key="child.id" :item="child" />
  </el-sub-menu>
  <el-menu-item v-else-if="item.type === 'menu'" :index="item.path || `menu-${item.id}`">
    <el-icon><component :is="icon" /></el-icon>
    <template #title>{{ item.name }}</template>
  </el-menu-item>
</template>
