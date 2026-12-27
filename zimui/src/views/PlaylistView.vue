<script setup lang="ts">
import { computed, ref, type Ref, onMounted, watch } from 'vue'
import { useDisplay } from 'vuetify'
import { useMainStore } from '@/stores/main'
import { useRoute, useRouter } from 'vue-router'

import type { Playlist } from '@/types/Playlists'
import { formatDate, formatTimestamp, sumDurations } from '@/utils/format-utils'

import PlaylistPanelItem from '@/components/playlist/panel/PlaylistPanelItem.vue'
import LanguageSettingsButton from '@/components/language/LanguageSettingsButton.vue'
import thumbnailPlaceholder from '@/assets/images/thumbnail-placeholder.jpg'
import { polyfillThumbnail } from '@/plugins/webp-hero'

const main = useMainStore()
const route = useRoute()
const router = useRouter()
const slug: string = route.params.slug as string

const playlist: Ref<Playlist> = ref<Playlist>() as Ref<Playlist>
const thumbnailSrc = ref('')
const isLoading = ref(true)

// Fetch playlist data
const fetchPlaylistData = async function () {
  if (slug) {
    try {
      const resp = await main.fetchPlaylist(slug)
      if (resp) {
        playlist.value = resp
        isLoading.value = false
      }
    } catch {
      main.setErrorMessage('An unexpected error occured when fetching playlist data.')
    }
  }
}

const filteredVideos = computed(() =>
  playlist.value ? main.filterVideos(playlist.value.videos) : []
)

const filteredDuration = computed(() =>
  formatTimestamp(sumDurations(filteredVideos.value.map((video) => video.duration)))
)

const onPlayAllClick = function () {
  const firstVideo = filteredVideos.value[0]
  if (!firstVideo) return
  main.setShuffle(false)
  router.push({
    name: 'watch-video',
    params: { slug: firstVideo.slug },
    query: { list: slug }
  })
}

const onShuffleClick = function () {
  if (!filteredVideos.value.length) return
  main.setShuffle(true)
  const randomIndex = Math.floor(Math.random() * filteredVideos.value.length)
  const randomVideo = filteredVideos.value[randomIndex]
  router.push({
    name: 'watch-video',
    params: { slug: randomVideo?.slug },
    query: { list: slug }
  })
}

// Fetch the data on component mount
onMounted(() => {
  fetchPlaylistData()
    .then(() => {
      if (!playlist.value.thumbnailPath) return
      thumbnailSrc.value = playlist.value.thumbnailPath
    })
    .then(async () => {
      if (!thumbnailSrc.value) return
      thumbnailSrc.value = await polyfillThumbnail(thumbnailSrc.value)
    })
})

const { mdAndDown } = useDisplay()

// Update the document title with the playlist title
watch(
  () => playlist.value,
  () => {
    if (playlist.value) document.title = playlist.value.title
  }
)
</script>

<template>
  <div v-if="isLoading" class="container h-screen d-flex justify-center align-center">
    <v-progress-circular class="d-inline" indeterminate></v-progress-circular>
  </div>
  <v-container v-else :fluid="mdAndDown">
    <v-row>
      <v-spacer />
      <v-col cols="12" md="5" lg="4" xl="3" xxl="2">
        <v-card flat class="header-card rounded-lg border-thin pa-5">
          <v-img
            :lazy-src="thumbnailPlaceholder"
            :src="thumbnailSrc"
            min-width="125"
            max-width="400"
            aspect-ratio="16/9"
            class="d-block rounded-lg"
          />

          <p class="playlist-title text-headline-small font-weight-bold mt-4">
            {{ playlist.title }}
          </p>
          <p class="playlist-channel text-body-large font-weight-medium mt-2">
            {{ playlist.author.channelTitle }}
          </p>
          <p class="playlist-info text-body-small mt-1 d-flex flex-column">
            <span>
              <v-icon>mdi-video-outline</v-icon> {{ filteredVideos.length }}
              {{ filteredVideos.length === 1 ? 'video' : 'videos' }}
            </span>
            <span> Published on {{ formatDate(playlist.publicationDate) }} </span>
            <span> <v-icon>mdi-clock-outline</v-icon> Total Duration: {{ filteredDuration }} </span>
          </p>
          <div class="mt-6 d-flex align-center justify-center">
            <v-btn
              class="border-thin flex-fill mr-2"
              rounded="lg"
              prepend-icon="mdi-play"
              variant="flat"
              :disabled="!filteredVideos.length"
              @click="onPlayAllClick"
            >
              Play All
            </v-btn>
            <v-btn
              class="border-thin flex-fill"
              rounded="lg"
              prepend-icon="mdi-shuffle"
              variant="flat"
              :disabled="!filteredVideos.length"
              @click="onShuffleClick"
            >
              Shuffle
            </v-btn>
          </div>

          <language-settings-button class="mt-2" block />
          <v-btn
            class="mt-2 border-thin"
            rounded="lg"
            :to="{ name: 'playlists' }"
            flat
            block
            color="medium-emphasis"
          >
            <v-icon icon="mdi-arrow-left" start></v-icon>
            Back to Playlists
          </v-btn>
          <p
            v-if="playlist.description !== ''"
            class="playlist-description text-body-small text-pre-wrap mt-4"
          >
            {{ playlist.description }}
          </p>
        </v-card>
      </v-col>
      <v-col cols="12" md="7" lg="8" xl="6" xxl="4">
        <v-container v-if="!filteredVideos.length" class="pa-0">
          <v-alert type="info" variant="tonal">
            No videos in this playlist match your language selection.
          </v-alert>
        </v-container>
        <v-container v-else class="pa-0">
          <v-row density="compact">
            <v-col
              v-for="(video, idx) in filteredVideos"
              :key="video.id"
              cols="12"
              class="py-0 my-0"
            >
              <playlist-panel-item
                :video="video"
                :order="idx + 1"
                :playlist-slug="slug"
                :selected="false"
              />
            </v-col>
          </v-row>
        </v-container>
      </v-col>
      <v-spacer />
    </v-row>
  </v-container>
</template>
