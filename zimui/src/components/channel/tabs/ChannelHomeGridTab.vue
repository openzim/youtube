<script setup lang="ts">
import { computed, ref, onMounted, watch } from 'vue'

import { useMainStore } from '@/stores/main'
import type { VideoPreview } from '@/types/Videos'

import VideoGrid from '@/components/video/VideoGrid.vue'
import TabInfo from '@/components/common/ViewInfo.vue'
import type { Playlist } from '@/types/Playlists'

const main = useMainStore()
const videos = ref<VideoPreview[]>([])
const playlist = ref<Playlist>()
const isLoading = ref(true)

// Watch for changes in the main playlist
watch(
  () => main.channel?.firstPlaylist,
  () => {
    fetchData()
  }
)

// Fetch the videos for the main playlist
const fetchData = async function () {
  if (main.channel?.firstPlaylist) {
    try {
      const resp = await main.fetchPlaylist(main.channel?.firstPlaylist)
      if (resp) {
        playlist.value = resp
        videos.value = resp.videos
        isLoading.value = false
      }
    } catch {
      main.setErrorMessage('An unexpected error occured when fetching videos.')
    }
  }
}

// Fetch the data on component mount
onMounted(() => {
  fetchData()
})

const filteredVideos = computed(() => main.filterVideos(videos.value))
</script>

<template>
  <div v-if="isLoading" class="container mt-8 d-flex justify-center">
    <v-progress-circular class="d-inline" indeterminate></v-progress-circular>
  </div>
  <div v-else>
    <tab-info
      :title="playlist?.title || 'Main Playlist'"
      :count="filteredVideos.length"
      :count-text="filteredVideos.length === 1 ? 'video' : 'videos'"
      icon="mdi-video-outline"
    />
    <video-grid
      v-if="filteredVideos.length"
      :videos="filteredVideos"
      :playlist-slug="main.channel?.firstPlaylist"
    />
    <v-container v-else>
      <v-alert type="info" variant="tonal">
        No videos match your language selection. Use the Languages button to change it.
      </v-alert>
    </v-container>
  </div>
</template>
