<script setup lang="ts">
import { useMainStore } from '@/stores/main'

const props = defineProps<{
  small?: boolean
  block?: boolean
}>()

const main = useMainStore()
</script>

<template>
  <v-btn
    v-if="main.hasLanguageSettings"
    class="border-thin"
    :size="props.small ? 'small' : 'default'"
    :block="props.block"
    flat
    @click="main.isLanguageSettingsOpen = true"
  >
    <v-icon icon="mdi-translate" start></v-icon>
    Languages
  </v-btn>
</template>
