<script setup lang="ts">
import ErrorState from '@/components/ErrorState.vue'
</script>

<template>
  <ErrorState
    code="403"
    title="没有访问权限"
    description="当前账号没有访问该页面所需的权限。如需使用，请联系管理员为你的角色分配对应权限。"
  />
</template>
