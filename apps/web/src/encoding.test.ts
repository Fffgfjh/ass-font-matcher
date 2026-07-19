import { describe, expect, it } from 'vitest'
import { decodeSubtitle, SubtitleDecodeError } from './encoding'

const bytes = (...values: number[]) => new Uint8Array(values).buffer

describe('subtitle encoding', () => {
  it('decodes UTF-8 with and without BOM', () => {
    expect(decodeSubtitle(new TextEncoder().encode('字幕').buffer).text).toBe('字幕')
    expect(decodeSubtitle(bytes(0xef, 0xbb, 0xbf, 0x41)).text).toBe('A')
  })

  it('detects UTF-16 LE/BE BOM', () => {
    expect(decodeSubtitle(bytes(0xff, 0xfe, 0x41, 0)).text).toBe('A')
    expect(decodeSubtitle(bytes(0xfe, 0xff, 0, 0x41)).text).toBe('A')
  })

  it('detects BOM-less UTF-16 text', () => {
    const le = new Uint8Array([...'[Events]'.repeat(8)].flatMap((char) => [char.charCodeAt(0), 0])).buffer
    const be = new Uint8Array([...'[Events]'.repeat(8)].flatMap((char) => [0, char.charCodeAt(0)])).buffer
    expect(decodeSubtitle(le).encoding).toBe('utf-16le')
    expect(decodeSubtitle(be).encoding).toBe('utf-16be')
  })

  it('throws on invalid UTF-8 and supports manual re-decode', () => {
    expect(() => decodeSubtitle(bytes(0xff, 0xff, 0x41))).toThrow(SubtitleDecodeError)
    expect(decodeSubtitle(bytes(0xa4, 0xa4), 'big5').text).toBe('中')
    expect(decodeSubtitle(bytes(0x82, 0xa0), 'shift_jis').text).toBe('あ')
    expect(decodeSubtitle(bytes(0xd6, 0xd0), 'gb18030').text).toBe('中')
  })
})
