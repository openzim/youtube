import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Channel } from '@/types/Channel'
import type { PlaylistPreview } from '@/types/Playlists'
import type { VideoPreview } from '@/types/Videos'
import {
  NO_SUBTITLES,
  defaultLanguageSelection,
  filterPlaylistPreviews,
  filterVideos,
  findLanguage,
  matchesLanguageSelection,
  normalizeLanguageSelection,
  readerLanguages
} from '@/utils/language-filter'

const channel: Channel = {
  id: 'channel-id',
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
    { code: 'fr', name: 'French - Français' },
    { code: 'de', name: 'German - Deutsch' }
  ]
}

const video = (
  slug: string,
  audioLanguage: string | null,
  subtitleCodes: string[],
  duration = 'PT10S'
): VideoPreview => ({
  slug,
  id: slug,
  title: slug,
  duration,
  audioLanguage: audioLanguage
    ? { code: audioLanguage, name: `${audioLanguage} - ${audioLanguage}` }
    : null,
  subtitleList: subtitleCodes.map((code) => ({ code, name: `${code} - ${code}` }))
})

function mockReaderLanguages(languages: string[]) {
  vi.spyOn(window.navigator, 'languages', 'get').mockReturnValue(languages)
  vi.spyOn(window.navigator, 'language', 'get').mockReturnValue(languages[0] ?? '')
}

describe('language filter utilities', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('reads the languages of the reader, including the one of the Kiwix reader', () => {
    mockReaderLanguages(['fr-FR', 'en'])
    window.history.replaceState({}, '', '/?lang=de')
    expect(readerLanguages()).toEqual(['de', 'fr-FR', 'en', 'fr-FR'])
    window.history.replaceState({}, '', '/')
  })

  it('finds the best available language code', () => {
    const available = [{ code: 'en' }, { code: 'fr' }, { code: 'pt-BR' }]
    expect(findLanguage(['FR-ca'], available)).toBe('fr')
    expect(findLanguage(['pt'], available)).toBe('pt-BR')
    expect(findLanguage(['ja', 'en-GB'], available)).toBe('en')
    expect(findLanguage(['ja'], available)).toBeNull()
  })

  it('defaults to all audio languages and the reader language plus no subtitles', () => {
    mockReaderLanguages(['fr-FR'])
    expect(defaultLanguageSelection(channel)).toEqual({
      audio: ['en', 'fr'],
      subtitles: ['fr', NO_SUBTITLES]
    })
  })

  it('defaults to the fake no-subtitles language when the reader language is missing', () => {
    mockReaderLanguages(['ja'])
    expect(defaultLanguageSelection(channel)).toEqual({
      audio: ['en', 'fr'],
      subtitles: [NO_SUBTITLES]
    })
  })

  it('defaults to no subtitles when the ZIM has no subtitle', () => {
    mockReaderLanguages(['fr'])
    expect(defaultLanguageSelection({ ...channel, subtitleLanguages: [] })).toEqual({
      audio: ['en', 'fr'],
      subtitles: [NO_SUBTITLES]
    })
  })

  it('keeps a stored selection valid for the current ZIM', () => {
    expect(
      normalizeLanguageSelection({ audio: ['fr', 'ja'], subtitles: ['de', 'ja'] }, channel)
    ).toEqual({ audio: ['fr'], subtitles: ['de'] })
  })

  it('rejects a stored selection with no valid audio or subtitle language', () => {
    expect(normalizeLanguageSelection({ audio: ['ja'], subtitles: ['en'] }, channel)).toBeNull()
    expect(normalizeLanguageSelection({ audio: ['en'], subtitles: ['ja'] }, channel)).toBeNull()
    expect(normalizeLanguageSelection({ audio: ['en'], subtitles: [] }, channel)).toBeNull()
    expect(normalizeLanguageSelection('invalid', channel)).toBeNull()
    expect(
      normalizeLanguageSelection({ audio: ['en'], subtitles: [NO_SUBTITLES] }, channel)
    ).toEqual({ audio: ['en'], subtitles: [NO_SUBTITLES] })
  })

  it('matches audio and subtitle combinations', () => {
    const selection = { audio: ['en'], subtitles: ['fr', 'de'] }
    expect(matchesLanguageSelection({ audio: 'en', subtitles: ['fr', 'en'] }, selection)).toBe(true)
    expect(matchesLanguageSelection({ audio: 'fr', subtitles: ['fr'] }, selection)).toBe(false)
    expect(matchesLanguageSelection({ audio: 'en', subtitles: ['en'] }, selection)).toBe(false)
    // a video with unknown audio language matches any audio selection
    expect(matchesLanguageSelection({ audio: null, subtitles: ['de'] }, selection)).toBe(true)
  })

  it('accepts any video when the fake no-subtitles language is selected', () => {
    expect(
      matchesLanguageSelection(
        { audio: 'en', subtitles: [] },
        { audio: [], subtitles: [NO_SUBTITLES] }
      )
    ).toBe(true)
    expect(
      matchesLanguageSelection({ audio: 'en', subtitles: [] }, { audio: [], subtitles: ['en'] })
    ).toBe(false)
    expect(
      matchesLanguageSelection(
        { audio: 'en', subtitles: ['en'] },
        { audio: [], subtitles: [NO_SUBTITLES] }
      )
    ).toBe(true)
  })

  it('shows every video with the default selection', () => {
    mockReaderLanguages(['fr-FR'])
    const videos = [
      video('with-fr', 'en', ['fr']),
      video('with-de', 'en', ['de']),
      video('without-subtitles', 'fr', [])
    ]
    expect(filterVideos(videos, defaultLanguageSelection(channel))).toEqual(videos)
  })

  it('does not filter anything while settings are not loaded', () => {
    const videos = [video('a', 'en', []), video('b', 'fr', ['de'])]
    expect(filterVideos(videos, null)).toBe(videos)
    expect(filterVideos(videos, { audio: ['en'], subtitles: [NO_SUBTITLES] })).toHaveLength(1)
  })

  it('filters playlist previews and updates their count, main video and duration', () => {
    const playlists: PlaylistPreview[] = [
      {
        slug: 'mixed',
        id: 'mixed',
        title: 'Mixed',
        videosCount: 2,
        mainVideoSlug: 'first',
        duration: 'PT30S',
        languageGroups: [
          {
            audioLanguage: 'fr',
            subtitleLanguages: ['de'],
            videos: [{ slug: 'first', duration: 'PT10S' }]
          },
          {
            audioLanguage: 'en',
            subtitleLanguages: [],
            videos: [{ slug: 'second', duration: 'PT20S' }]
          }
        ]
      },
      {
        slug: 'other',
        id: 'other',
        title: 'Other',
        videosCount: 1,
        mainVideoSlug: 'third',
        duration: 'PT10S',
        languageGroups: [
          {
            audioLanguage: 'fr',
            subtitleLanguages: ['fr'],
            videos: [{ slug: 'third', duration: 'PT10S' }]
          }
        ]
      },
      {
        slug: 'legacy',
        id: 'legacy',
        title: 'Legacy',
        videosCount: 1,
        mainVideoSlug: 'fourth',
        duration: 'PT10S'
      }
    ]
    const filtered = filterPlaylistPreviews(playlists, {
      audio: ['en'],
      subtitles: [NO_SUBTITLES]
    })
    expect(filtered.map((playlist) => playlist.slug)).toEqual(['mixed', 'legacy'])
    expect(filtered[0]).toMatchObject({
      videosCount: 1,
      mainVideoSlug: 'second',
      duration: 'PT20S'
    })
  })
})
