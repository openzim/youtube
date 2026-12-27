import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import { useMainStore } from '@/stores/main'
import type { Channel } from '@/types/Channel'
import { NO_SUBTITLES } from '@/utils/language-filter'

const makeChannel = (id: string): Channel => ({
  id,
  title: 'Channel',
  description: '',
  channelName: 'Channel',
  channelDescription: '',
  joinedDate: '2024-01-01',
  playlistCount: 1,
  audioLanguages: [
    { code: 'en', name: 'English - English' },
    { code: 'fr', name: 'French - Français' }
  ],
  subtitleLanguages: [
    { code: 'en', name: 'English - English' },
    { code: 'fr', name: 'French - Français' }
  ]
})

describe('main store language settings', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    window.localStorage.clear()
    vi.spyOn(window.navigator, 'languages', 'get').mockReturnValue(['fr-FR'])
    vi.spyOn(window.navigator, 'language', 'get').mockReturnValue('fr-FR')
  })

  it('selects all audio languages and the reader subtitle language by default', () => {
    const store = useMainStore()
    store.channel = makeChannel('channel-a')
    store.initializeLanguageSettings()
    expect(store.languageSettings).toEqual({
      audio: ['en', 'fr'],
      subtitles: ['fr', NO_SUBTITLES]
    })
    expect(store.hasLanguageSettings).toBe(true)
    expect(store.selectedSubtitleCodes).toEqual(['fr'])
  })

  it('remembers the selection for the same channel across ZIM updates', () => {
    const store = useMainStore()
    store.channel = makeChannel('channel-a')
    store.saveLanguageSettings({ audio: ['en'], subtitles: ['en', NO_SUBTITLES] })

    setActivePinia(createPinia())
    const nextStore = useMainStore()
    nextStore.channel = makeChannel('channel-a')
    nextStore.initializeLanguageSettings()
    expect(nextStore.languageSettings).toEqual({
      audio: ['en'],
      subtitles: ['en', NO_SUBTITLES]
    })
  })

  it('does not share the selection with another channel', () => {
    const store = useMainStore()
    store.channel = makeChannel('channel-a')
    store.saveLanguageSettings({ audio: ['en'], subtitles: ['en'] })

    setActivePinia(createPinia())
    const otherStore = useMainStore()
    otherStore.channel = makeChannel('channel-b')
    otherStore.initializeLanguageSettings()
    expect(otherStore.languageSettings).toEqual({
      audio: ['en', 'fr'],
      subtitles: ['fr', NO_SUBTITLES]
    })
  })

  it('resets a selection which is no longer valid in the ZIM', () => {
    const store = useMainStore()
    store.channel = makeChannel('channel-a')
    store.saveLanguageSettings({ audio: ['en'], subtitles: ['en'] })

    setActivePinia(createPinia())
    const nextStore = useMainStore()
    nextStore.channel = {
      ...makeChannel('channel-a'),
      audioLanguages: [{ code: 'fr', name: 'French - Français' }],
      subtitleLanguages: [{ code: 'fr', name: 'French - Français' }]
    }
    nextStore.initializeLanguageSettings()
    expect(nextStore.languageSettings).toEqual({
      audio: ['fr'],
      subtitles: ['fr', NO_SUBTITLES]
    })
  })
})
