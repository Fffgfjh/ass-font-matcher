import type { DetectedEncoding, ManualEncoding } from './types'

export class SubtitleDecodeError extends Error {
  constructor(message = '无法以 UTF-8 解码此文件') {
    super(message)
    this.name = 'SubtitleDecodeError'
  }
}

export interface DecodedSubtitle {
  text: string
  encoding: DetectedEncoding
}

const decode = (bytes: Uint8Array, encoding: DetectedEncoding, offset = 0) => {
  try {
    return new TextDecoder(encoding, { fatal: true }).decode(bytes.subarray(offset))
  } catch {
    throw new SubtitleDecodeError(`无法以 ${encoding} 解码此文件`)
  }
}

function looksLikeUtf16(bytes: Uint8Array): 'utf-16le' | 'utf-16be' | null {
  const sample = bytes.subarray(0, Math.min(bytes.length, 512))
  if (sample.length < 4) return null
  let evenZeros = 0
  let oddZeros = 0
  for (let index = 0; index < sample.length; index += 1) {
    if (sample[index] === 0) (index % 2 === 0 ? evenZeros++ : oddZeros++)
  }
  const pairs = Math.floor(sample.length / 2)
  if (oddZeros / pairs > 0.3 && evenZeros / pairs < 0.08) return 'utf-16le'
  if (evenZeros / pairs > 0.3 && oddZeros / pairs < 0.08) return 'utf-16be'
  return null
}

export function decodeSubtitle(buffer: ArrayBuffer, manualEncoding?: ManualEncoding): DecodedSubtitle {
  const bytes = new Uint8Array(buffer)
  if (manualEncoding) return { text: decode(bytes, manualEncoding), encoding: manualEncoding }

  if (bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf) {
    return { text: decode(bytes, 'utf-8', 3), encoding: 'utf-8' }
  }
  if (bytes[0] === 0xff && bytes[1] === 0xfe) {
    return { text: decode(bytes, 'utf-16le', 2), encoding: 'utf-16le' }
  }
  if (bytes[0] === 0xfe && bytes[1] === 0xff) {
    return { text: decode(bytes, 'utf-16be', 2), encoding: 'utf-16be' }
  }

  const utf16 = looksLikeUtf16(bytes)
  if (utf16) return { text: decode(bytes, utf16), encoding: utf16 }
  return { text: decode(bytes, 'utf-8'), encoding: 'utf-8' }
}
