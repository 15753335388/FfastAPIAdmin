<script setup lang="ts">
import ErrorState from '@/components/ErrorState.vue'
</script>

<template>
  <ErrorState
    code="404"
    title="页面不存在"
    description="你访问的地址不存在，或者对应页面已经被移除。"
  />
</template>
