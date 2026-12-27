import { defineStore } from 'pinia'
import axios, { AxiosError } from 'axios'
import type { Channel } from '@/types/Channel'
import type { HomePlaylists, LoopOptions, Playlist, Playlists } from '@/types/Playlists'
import type { Video, VideoPreview } from '@/types/Videos'
import {
  NO_SUBTITLES,
  defaultLanguageSelection,
  filterVideos as filterVideosByLanguage,
  normalizeLanguageSelection,
  type LanguageSelection
} from '@/utils/language-filter'

export type RootState = {
  channel: Channel | null
  isLoading: boolean
  errorMessage: string
  errorDetails: string
  loop: LoopOptions
  shuffle: boolean
  theaterMode: boolean
  languageSettings: LanguageSelection | null
  isLanguageSettingsOpen: boolean
}

export const useMainStore = defineStore('main', {
  state: () =>
    ({
      channel: null,
      isLoading: false,
      errorMessage: '',
      errorDetails: '',
      loop: 'off',
      shuffle: false,
      theaterMode: false,
      languageSettings: null,
      isLanguageSettingsOpen: false
    }) as RootState,
  getters: {
    audioLanguageCatalog: (state) => state.channel?.audioLanguages ?? [],
    subtitleLanguageCatalog: (state) => state.channel?.subtitleLanguages ?? [],
    showAudioLanguageSelection: (state) => (state.channel?.audioLanguages?.length ?? 0) > 1,
    showSubtitleLanguageSelection: (state) => (state.channel?.subtitleLanguages?.length ?? 0) > 0,
    hasLanguageSettings: (state) =>
      (state.channel?.audioLanguages?.length ?? 0) > 1 ||
      (state.channel?.subtitleLanguages?.length ?? 0) > 0,
    /** Subtitle codes to give to the video player, null while settings are not loaded */
    selectedSubtitleCodes: (state): string[] | null => {
      if (!state.languageSettings) return null
      return state.languageSettings.subtitles.filter((code) => code !== NO_SUBTITLES)
    }
  },
  actions: {
    async fetchChannel() {
      this.isLoading = true
      this.errorMessage = ''
      this.errorDetails = ''

      return axios.get('./channel.json').then(
        (response) => {
          this.isLoading = false
          this.channel = response.data as Channel
          this.initializeLanguageSettings()
        },
        (error) => {
          this.isLoading = false
          this.channel = null
          this.errorMessage = 'Failed to load channel data.'
          if (error instanceof AxiosError) {
            this.handleAxiosError(error)
          }
        }
      )
    },
    async fetchPlaylist(title: string) {
      this.isLoading = true
      this.errorMessage = ''
      this.errorDetails = ''

      return axios.get(`./playlists/${title}.json`).then(
        (response) => {
          this.isLoading = false
          this.checkResponseObject(response.data, 'Playlist not found.')
          return response.data as Playlist
        },
        (error) => {
          this.isLoading = false
          this.errorMessage = 'Failed to load playlist data.'
          if (error instanceof AxiosError) {
            this.handleAxiosError(error)
          }
        }
      )
    },
    async fetchHomePlaylists() {
      this.isLoading = true
      this.errorMessage = ''
      this.errorDetails = ''

      return axios.get('./home_playlists.json').then(
        (response) => {
          this.isLoading = false
          return response.data as HomePlaylists
        },
        (error) => {
          this.isLoading = false
          this.errorMessage = 'Failed to load home playlists.'
          if (error instanceof AxiosError) {
            this.handleAxiosError(error)
          }
        }
      )
    },
    async fetchPlaylists() {
      this.isLoading = true
      this.errorMessage = ''
      this.errorDetails = ''

      return axios.get('./playlists.json').then(
        (response) => {
          this.isLoading = false
          return response.data as Playlists
        },
        (error) => {
          this.isLoading = false
          this.errorMessage = 'Failed to load playlists data.'
          if (error instanceof AxiosError) {
            this.handleAxiosError(error)
          }
        }
      )
    },
    async fetchVideo(slug: string) {
      this.isLoading = true
      this.errorMessage = ''
      this.errorDetails = ''

      return axios.get(`./videos/${slug}.json`).then(
        (response) => {
          this.isLoading = false
          this.checkResponseObject(response.data, 'Video not found.')
          const video: Video = response.data
          return video
        },
        (error) => {
          this.isLoading = false
          this.errorMessage = 'Failed to load video data.'
          if (error instanceof AxiosError) {
            this.handleAxiosError(error)
          }
        }
      )
    },
    checkResponseObject(response: unknown, msg: string = '') {
      if (response === null || typeof response !== 'object') {
        if (msg !== '') {
          this.errorDetails = msg
        }
        throw new Error('Invalid response object.')
      }
    },
    handleAxiosError(error: AxiosError<object>) {
      if (axios.isAxiosError(error) && error.response) {
        const status = error.response.status
        switch (status) {
          case 400:
            this.errorDetails =
              'HTTP 400: Bad Request. The server could not understand the request.'
            break
          case 404:
            this.errorDetails =
              'HTTP 404: Not Found. The requested resource could not be found on the server.'
            break
          case 500:
            this.errorDetails =
              'HTTP 500: Internal Server Error. The server encountered an unexpected error.'
            break
        }
      }
    },
    setErrorMessage(message: string) {
      this.errorMessage = message
    },
    setLoop(value: LoopOptions) {
      this.loop = value
    },
    setShuffle(value: boolean) {
      this.shuffle = value
    },
    languageSettingsStorageKey(): string {
      // Settings follow the channel across ZIM updates, but are not shared
      // between ZIM files made from different channels.
      return `youtube2zim-ui-language-settings:${this.channel?.id ?? 'default'}`
    },
    initializeLanguageSettings() {
      let stored: unknown = null
      try {
        stored = JSON.parse(
          window.localStorage.getItem(this.languageSettingsStorageKey()) ?? 'null'
        )
      } catch {
        stored = null
      }
      this.languageSettings =
        normalizeLanguageSelection(stored, this.channel) ?? defaultLanguageSelection(this.channel)
    },
    saveLanguageSettings(selection: LanguageSelection) {
      this.languageSettings = {
        audio: [...selection.audio],
        subtitles: [...selection.subtitles]
      }
      try {
        window.localStorage.setItem(
          this.languageSettingsStorageKey(),
          JSON.stringify(this.languageSettings)
        )
      } catch {
        console.warn('Could not save language settings to localStorage.')
      }
    },
    filterVideos(videos: VideoPreview[]): VideoPreview[] {
      return filterVideosByLanguage(videos, this.languageSettings)
    }
  }
})
