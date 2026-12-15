import { LinkifyIt } from 'linkify-it'

const linkify = new LinkifyIt({ fuzzyLink: true })

export type VideoDescriptionPart = [string, 'a' | 'span' | 'br' | 'timestamp', number?]

export const formatVideoDescription = (text: string): VideoDescriptionPart[] => {
  const desc: VideoDescriptionPart[] = []

  const appendText = (value: string) => {
    const timestamps = /\b(?:(?:\d{1,2}:)?\d{1,2}):[0-5]\d\b/g
    let lastIndex = 0

    for (const match of value.matchAll(timestamps)) {
      const index = match.index
      if (lastIndex < index) {
        desc.push([value.slice(lastIndex, index), 'span'])
      }

      const parts = match[0].split(':')
      const seconds = parts.reduce((total, part) => total * 60 + Number(part), 0)
      desc.push([match[0], 'timestamp', seconds])
      lastIndex = index + match[0].length
    }

    if (lastIndex < value.length) {
      desc.push([value.slice(lastIndex), 'span'])
    }
  }

  if (linkify.test(text)) {
    const matches = linkify.match(text) || []
    let lastIndex = 0
    for (const match of matches) {
      if (lastIndex < match.index) {
        appendText(text.slice(lastIndex, match.index))
      }
      desc.push([match.url, 'a'])
      lastIndex = match.lastIndex
    }
    if (lastIndex < text.length) {
      appendText(text.slice(lastIndex))
    }
  } else {
    appendText(text)
  }

  if (!text) {
    desc.push(['', 'br'])
  }

  return desc
}
