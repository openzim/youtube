import type { Channel, Language } from '@/types/Channel'
import type { PlaylistPreview, PlaylistPreviewVideo } from '@/types/Playlists'
import type { VideoPreview } from '@/types/Videos'
import type Subtitle from '@/types/Videos'
import { sumDurations } from '@/utils/format-utils'

/** Fake subtitle language standing for videos without any subtitle. */
export const NO_SUBTITLES = 'no-subtitles'

export interface LanguageSelection {
  audio: string[]
  subtitles: string[]
}

type VideoLanguageFields = {
  audioLanguage?: Language | string | null
  subtitleList?: Subtitle[]
}

type CompactVideoLanguageFields = {
  audioLanguage?: string | null
  subtitleLanguages?: string[]
}

/**
 * Languages the reader prefers, most wanted first: the language given by a
 * Kiwix reader in the URL if any, then those of the browser.
 */
export function readerLanguages(): string[] {
  const wanted: string[] = []
  try {
    const queryLanguage = new URLSearchParams(window.location.search).get('lang')
    if (queryLanguage) wanted.push(...queryLanguage.split(','))
  } catch {
    // not in a browser, or an invalid URL
  }
  if (typeof navigator !== 'undefined') {
    if (navigator.languages?.length) wanted.push(...navigator.languages)
    if (navigator.language) wanted.push(navigator.language)
  }
  return wanted.map((language) => language.trim()).filter(Boolean)
}

/**
 * Best available language code for a list of wanted languages, null if none
 * fits. A regional variant falls back on its base language ("fr-CA" matches
 * "fr"), and a base language matches its first regional variant.
 */
export function findLanguage(
  wanted: readonly string[],
  available: readonly { code: string }[]
): string | null {
  if (!available.length) return null
  const byLowerCase = new Map(
    available.map((language) => [language.code.toLowerCase(), language.code])
  )
  for (const candidate of wanted) {
    const code = candidate.toLowerCase()
    const exact = byLowerCase.get(code)
    if (exact) return exact
    const base = code.split('-')[0] ?? ''
    const baseMatch = byLowerCase.get(base)
    if (baseMatch) return baseMatch
    const variant = available.find((language) => language.code.toLowerCase().startsWith(`${base}-`))
    if (variant) return variant.code
  }
  return null
}

/** Default selection: all audio languages and the reader language for subtitles. */
export function defaultLanguageSelection(channel: Channel | null): LanguageSelection {
  const audioLanguages = channel?.audioLanguages ?? []
  const subtitleLanguages = channel?.subtitleLanguages ?? []
  const audio = audioLanguages.map((language) => language.code)
  if (!subtitleLanguages.length) {
    return { audio, subtitles: [NO_SUBTITLES] }
  }
  const matched = findLanguage(readerLanguages(), subtitleLanguages)
  if (matched) {
    return { audio, subtitles: [matched] }
  }
  // Do not hide videos when none of their subtitle languages is known
  return { audio, subtitles: [...subtitleLanguages.map((language) => language.code), NO_SUBTITLES] }
}

/**
 * Selection stored for another build of the same book, or null if it cannot
 * be used with this build (unknown languages, empty selection).
 */
export function normalizeLanguageSelection(
  stored: unknown,
  channel: Channel | null
): LanguageSelection | null {
  if (!stored || typeof stored !== 'object') return null
  const audioCodes = (channel?.audioLanguages ?? []).map((language) => language.code)
  const subtitleOptions = [
    ...(channel?.subtitleLanguages ?? []).map((language) => language.code),
    NO_SUBTITLES
  ]
  const record = stored as Partial<Record<keyof LanguageSelection, unknown>>
  const rawAudio = Array.isArray(record.audio)
    ? record.audio.filter((code): code is string => typeof code === 'string')
    : []
  const rawSubtitles = Array.isArray(record.subtitles)
    ? record.subtitles.filter((code): code is string => typeof code === 'string')
    : []
  const audio = audioCodes.length ? rawAudio.filter((code) => audioCodes.includes(code)) : []
  const subtitles = rawSubtitles.filter((code) => subtitleOptions.includes(code))
  if (audioCodes.length && !audio.length) return null
  if (!subtitles.length) return null
  return { audio, subtitles }
}

export function videoAudioCode(video: VideoLanguageFields): string | null {
  const value = video.audioLanguage
  if (!value) return null
  return typeof value === 'string' ? value : value.code
}

export function videoSubtitleCodes(video: VideoLanguageFields): string[] {
  return (video.subtitleList ?? []).map((subtitle) => subtitle.code)
}

/**
 * Whether a video has at least one of the selected (audio, subtitles)
 * combinations. A video with unknown audio language matches any audio
 * selection; "No subtitles" matches videos without any subtitle track.
 */
export function matchesLanguageSelection(
  video: { audio: string | null; subtitles: string[] },
  selection: LanguageSelection | null
): boolean {
  if (!selection) return true
  if (selection.audio.length && video.audio && !selection.audio.includes(video.audio)) {
    return false
  }
  if (!selection.subtitles.length) return true
  const wantsNoSubtitles = selection.subtitles.includes(NO_SUBTITLES)
  const wantedSubtitles = selection.subtitles.filter((code) => code !== NO_SUBTITLES)
  if (!video.subtitles.length) return wantsNoSubtitles
  return video.subtitles.some((code) => wantedSubtitles.includes(code))
}

export function videoMatchesLanguageSelection(
  video: VideoLanguageFields,
  selection: LanguageSelection | null
): boolean {
  return matchesLanguageSelection(
    { audio: videoAudioCode(video), subtitles: videoSubtitleCodes(video) },
    selection
  )
}

export function filterVideos(
  videos: VideoPreview[],
  selection: LanguageSelection | null
): VideoPreview[] {
  if (!selection) return videos
  return videos.filter((video) => videoMatchesLanguageSelection(video, selection))
}

function playlistVideoMatches(
  video: PlaylistPreviewVideo,
  selection: LanguageSelection | null
): boolean {
  const fields: CompactVideoLanguageFields = {
    audioLanguage: video.audioLanguage ?? null,
    subtitleLanguages: video.subtitleLanguages ?? []
  }
  return matchesLanguageSelection(
    {
      audio: fields.audioLanguage ?? null,
      subtitles: fields.subtitleLanguages ?? []
    },
    selection
  )
}

/**
 * Filters playlist previews on the languages of their videos and updates the
 * count, main video and duration to the matching videos. Previews coming from
 * older ZIM files have no videoLanguages and are kept unchanged.
 */
export function filterPlaylistPreviews(
  playlists: PlaylistPreview[],
  selection: LanguageSelection | null
): PlaylistPreview[] {
  if (!selection) return playlists
  return playlists.flatMap((playlist) => {
    if (!playlist.videoLanguages) return [playlist]
    const matched = playlist.videoLanguages.filter((video) =>
      playlistVideoMatches(video, selection)
    )
    if (!matched.length) return []
    return [
      {
        ...playlist,
        videosCount: matched.length,
        mainVideoSlug: matched[0]?.slug ?? playlist.mainVideoSlug,
        duration: sumDurations(matched.map((video) => video.duration))
      }
    ]
  })
}
