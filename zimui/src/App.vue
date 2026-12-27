<script setup lang="ts">
import { onMounted } from 'vue'
import { RouterView } from 'vue-router'
import { useMainStore } from '@/stores/main'

import ErrorDisplay from '@/components/common/ErrorDisplay.vue'
import LanguageSettingsDialog from '@/components/language/LanguageSettingsDialog.vue'

const main = useMainStore()

onMounted(async () => {
  if (main.channel) return
  await main.fetchChannel()
})
</script>

<template>
  <v-app>
    <v-main>
      <div v-if="main.errorMessage">
        <error-display />
      </div>
      <div v-else>
        <router-view />
      </div>
    </v-main>
    <language-settings-dialog />
  </v-app>
</template>

<style scoped></style>
