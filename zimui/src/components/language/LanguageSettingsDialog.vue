<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { useMainStore } from '@/stores/main'
import { NO_SUBTITLES } from '@/utils/language-filter'

const main = useMainStore()

const draftAudio = ref<string[]>([])
const draftSubtitles = ref<string[]>([])
const audioError = ref('')
const subtitleError = ref('')

const isOpen = computed({
  get: () => main.isLanguageSettingsOpen,
  set: (value: boolean) => {
    main.isLanguageSettingsOpen = value
  }
})

const audioItems = computed(() =>
  main.audioLanguageCatalog.map((language) => ({
    title: language.name,
    value: language.code
  }))
)

const subtitleItems = computed(() => [
  ...main.subtitleLanguageCatalog.map((language) => ({
    title: language.name,
    value: language.code
  })),
  { title: 'No subtitles', value: NO_SUBTITLES }
])

const selectedRealSubtitleCount = computed(
  () => draftSubtitles.value.filter((code) => code !== NO_SUBTITLES).length
)
const tooManySubtitles = computed(() => selectedRealSubtitleCount.value > 5)

watch(
  () => main.isLanguageSettingsOpen,
  (open) => {
    if (!open) return
    draftAudio.value = [...(main.languageSettings?.audio ?? [])]
    draftSubtitles.value = [...(main.languageSettings?.subtitles ?? [NO_SUBTITLES])]
    audioError.value = ''
    subtitleError.value = ''
  }
)

const save = () => {
  let valid = true
  if (main.showAudioLanguageSelection && !draftAudio.value.length) {
    audioError.value = 'Select at least one audio language.'
    valid = false
  } else {
    audioError.value = ''
  }
  if (main.showSubtitleLanguageSelection && !draftSubtitles.value.length) {
    subtitleError.value = 'Select at least one subtitle language.'
    valid = false
  } else {
    subtitleError.value = ''
  }
  if (!valid) return
  main.saveLanguageSettings({
    audio: main.showAudioLanguageSelection
      ? draftAudio.value
      : main.audioLanguageCatalog.map((language) => language.code),
    subtitles: main.showSubtitleLanguageSelection ? draftSubtitles.value : [NO_SUBTITLES]
  })
  main.isLanguageSettingsOpen = false
}
</script>

<template>
  <v-dialog v-model="isOpen" max-width="600" scrollable>
    <v-card class="rounded-lg">
      <v-card-title class="d-flex align-center">
        <v-icon icon="mdi-translate" class="mr-2" />
        Video languages
      </v-card-title>
      <v-card-text>
        <p class="text-body-medium mb-4">
          Select the audio and subtitle languages you are interested in. Videos and playlists which
          do not match your choice are hidden.
        </p>

        <template v-if="main.showAudioLanguageSelection">
          <v-autocomplete
            v-model="draftAudio"
            :items="audioItems"
            label="Audio languages"
            multiple
            chips
            closable-chips
            clearable
            variant="outlined"
            density="comfortable"
            :error-messages="audioError"
            :menu-props="{ maxHeight: 320 }"
            class="mb-4"
          />
        </template>
        <p v-else-if="main.audioLanguageCatalog.length === 1" class="text-body-small mb-4">
          This ZIM has videos in a single audio language:
          {{ main.audioLanguageCatalog[0]?.name }}.
        </p>

        <template v-if="main.showSubtitleLanguageSelection">
          <v-autocomplete
            v-model="draftSubtitles"
            :items="subtitleItems"
            label="Subtitle languages"
            hint="At least one subtitle language must be selected. No subtitles also keeps videos without the selected subtitle languages."
            persistent-hint
            multiple
            chips
            closable-chips
            clearable
            variant="outlined"
            density="comfortable"
            :error-messages="subtitleError"
            :menu-props="{ maxHeight: 320 }"
            class="mb-4"
          />
          <v-alert
            v-if="tooManySubtitles"
            type="warning"
            variant="tonal"
            density="compact"
            class="mb-4"
          >
            You selected more than 5 subtitle languages. This may slow down the video player.
          </v-alert>
          <p class="text-body-small">
            Only the subtitle languages selected here are loaded in the video player. During
            playback, use the subtitles button in the video player controls to turn subtitles on or
            off, or to switch to another selected language.
          </p>
        </template>
        <p v-else class="text-body-small">This ZIM has no subtitles.</p>
      </v-card-text>
      <v-card-actions>
        <v-spacer />
        <v-btn variant="text" @click="isOpen = false">Cancel</v-btn>
        <v-btn color="primary" variant="flat" @click="save">Save</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>
