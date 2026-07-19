import { describe, expect, it } from 'vitest'
import { mergeUsages, parseAss, splitAssFields } from './parser'

const header = `[Script Info]\nTitle: test\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,Source Han Sans,40,&H00FFFFFF,&H0,&H0,&H0,-1,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1\nStyle: Alt,@Yu Mincho,40,&H00FFFFFF,&H0,&H0,&H0,0,-1,0,0,100,100,0,0,1,2,0,2,10,10,10,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n`

describe('ASS parser', () => {
  it('splits only the requested number of fields', () => {
    expect(splitAssFields('a,b,c,d', 3)).toEqual(['a', 'b', 'c,d'])
  })

  it('parses V4+ styles, dialogue commas, and ignores comments', () => {
    const result = parseAss(`${header}Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,你好, world\nComment: 0,0:00:00.00,0:00:01.00,Alt,,0,0,0,,忽略`, 'a.ass')
    expect(result.dialogueCount).toBe(1)
    expect(result.usages).toHaveLength(1)
    expect(result.usages[0].name).toBe('Source Han Sans')
    expect(result.usages[0].lines[0].text).toBe('你好, world')
    expect(result.usages[0].required_codepoints).toContain('你'.codePointAt(0))
  })

  it('handles reordered style and event formats', () => {
    const input = `[V4+ Styles]\nFormat: Italic, Fontname, Name, Bold\nStyle: -1,Noto Serif JP,Default,0\n[Events]\nFormat: Style, Text, Layer\nDialogue: Default,文字,0`
    const result = parseAss(input)
    expect(result.usages[0]).toMatchObject({ name: 'Noto Serif JP', bold: false, italic: true })
  })

  it('tracks inline font, reset, bold and italic run variants', () => {
    const result = parseAss(`${header}Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,A{\\fn@Yu Mincho\\b0\\i1}字{\\rAlt}文{\\r}B`)
    const byName = result.usages.reduce<Record<string, typeof result.usages>>((all, usage) => {
      ;(all[usage.name] ??= []).push(usage); return all
    }, {})
    expect(byName['Source Han Sans'][0].required_codepoints).toEqual(expect.arrayContaining([65, 66]))
    expect(byName['Yu Mincho'].some((usage) => usage.vertical && usage.italic)).toBe(true)
  })

  it('preserves numeric inline font weights', () => {
    const result = parseAss(`${header}Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,常{\\b700}粗{\\b0}细`)
    expect(result.usages.some((usage) => usage.bold === 700 && usage.required_codepoints.includes('粗'.codePointAt(0)!))).toBe(true)
    expect(result.usages.some((usage) => usage.bold === false && usage.required_codepoints.includes('细'.codePointAt(0)!))).toBe(true)
  })

  it('ignores drawing commands, overrides, line breaks and comments', () => {
    const result = parseAss(`${header}Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,前{\\p1}m 0 0 l 10 10{\\p0}后\\N行{\\bord2}字`)
    const chars = result.usages[0].required_codepoints.map((point) => String.fromCodePoint(point)).join('')
    expect(chars).toContain('前')
    expect(chars).toContain('后')
    expect(chars).not.toContain('m')
    expect(chars).not.toContain('0')
    expect(chars).not.toContain('b')
  })

  it('reset tags leave drawing mode', () => {
    const result = parseAss(`${header}Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,{\\p1}m 0 0{\\r}正常`)
    const chars = result.usages.flatMap((usage) => usage.required_codepoints).map((point) => String.fromCodePoint(point)).join('')
    expect(chars).toContain('正')
    expect(chars).toContain('常')
    expect(chars).not.toContain('m')
  })

  it('supports legacy V4 Styles', () => {
    const input = `[V4 Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, TertiaryColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, AlphaLevel, Encoding\nStyle: Default,MS Gothic,20,&Hfff,&Hfff,&Hfff,&H0,0,-1,1,1,0,2,10,10,10,0,128\n[Events]\nFormat: Marked, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\nDialogue: Marked=0,0:00:00,0:00:01,Default,,0,0,0,,字幕`
    expect(parseAss(input, 'old.ssa').usages[0]).toMatchObject({ name: 'MS Gothic', italic: true })
  })

  it('detects embedded font sections', () => {
    const result = parseAss(`${header}[Fonts]\nfontname: abc.ttf\nfontdata: !!`, 'embed.ass')
    expect(result.hasEmbeddedFonts).toBe(true)
    expect(result.warnings.join('')).toContain('[Fonts]')
  })

  it('merges the same usage without leaking lines into API fields', () => {
    const first = parseAss(`${header}Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,甲`, 'a.ass')
    const second = parseAss(`${header}Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,乙`, 'b.ass')
    const merged = mergeUsages([first, second])
    expect(merged).toHaveLength(1)
    expect(merged[0].files).toEqual(['a.ass', 'b.ass'])
    expect(merged[0].required_codepoints).toEqual(expect.arrayContaining(['甲'.codePointAt(0)!, '乙'.codePointAt(0)!]))
  })

  it('rejects empty and malformed input', () => {
    expect(() => parseAss('')).toThrow('为空')
    expect(() => parseAss('hello world')).toThrow('未找到有效')
  })
})
