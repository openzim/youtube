<script setup lang="ts">
import { computed, ref, onMounted, watch } from 'vue'

import { useMainStore } from '@/stores/main'
import type { PlaylistPreview } from '@/types/Playlists'
import { filterPlaylistPreviews } from '@/utils/language-filter'

import PlaylistGrid from '@/components/playlist/PlaylistGrid.vue'
import TabInfo from '@/components/common/ViewInfo.vue'

const main = useMainStore()
const playlists = ref<PlaylistPreview[]>([])
const isLoading = ref(true)

// Watch for changes in the main playlist
watch(
  () => main.channel?.id,
  () => {
    fetchData()
  }
)

// Fetch the playlists for the playlist tab
const fetchData = async function () {
  if (main.channel?.id) {
    try {
      const resp = await main.fetchPlaylists()
      if (resp) {
        playlists.value = resp.playlists
        isLoading.value = false
      }
    } catch {
      main.setErrorMessage('An unexpected error occured when fetching playlists.')
    }
  }
}

// Fetch the data on component mount
onMounted(() => {
  fetchData()
})

const visiblePlaylists = computed(() =>
  filterPlaylistPreviews(playlists.value, main.languageSettings)
)
</script>

<template>
  <div v-if="isLoading" class="container mt-8 d-flex justify-center">
    <v-progress-circular class="d-inline" indeterminate></v-progress-circular>
  </div>
  <div v-else>
    <tab-info
      :title="'Playlists from ' + main.channel?.title || ''"
      :count="visiblePlaylists.length"
      :count-text="visiblePlaylists.length === 1 ? 'playlist' : 'playlists'"
      icon="mdi-playlist-play"
    />
    <playlist-grid v-if="visiblePlaylists.length" :playlists="visiblePlaylists" />
    <v-container v-else>
      <v-alert type="info" variant="tonal">
        No playlists match your language selection. Use the Languages button to change it.
      </v-alert>
    </v-container>
  </div>
</template>
