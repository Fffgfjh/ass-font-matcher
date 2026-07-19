import type { FontRequest, LocalFontUsage, ParsedSubtitle } from './types'

interface StyleDefinition {
  name: string
  fontName: string
  bold: number | boolean | null
  italic: boolean | null
}

interface RunState extends StyleDefinition {
  drawing: number
}

interface UsageAccumulator {
  name: string
  vertical: boolean
  bold: number | boolean | null
  italic: boolean | null
  codepoints: Set<number>
  lines: Map<string, { file: string; line: number; text: string }>
}

const DEFAULT_STYLE_FORMAT_V4_PLUS = [
  'Name', 'Fontname', 'Fontsize', 'PrimaryColour', 'SecondaryColour', 'OutlineColour',
  'BackColour', 'Bold', 'Italic', 'Underline', 'StrikeOut', 'ScaleX', 'ScaleY',
  'Spacing', 'Angle', 'BorderStyle', 'Outline', 'Shadow', 'Alignment', 'MarginL',
  'MarginR', 'MarginV', 'Encoding',
]
const DEFAULT_STYLE_FORMAT_V4 = [
  'Name', 'Fontname', 'Fontsize', 'PrimaryColour', 'SecondaryColour', 'TertiaryColour',
  'BackColour', 'Bold', 'Italic', 'BorderStyle', 'Outline', 'Shadow', 'Alignment',
  'MarginL', 'MarginR', 'MarginV', 'AlphaLevel', 'Encoding',
]
const DEFAULT_EVENT_FORMAT = [
  'Layer', 'Start', 'End', 'Style', 'Name', 'MarginL', 'MarginR', 'MarginV', 'Effect', 'Text',
]

const normalizedKey = (value: string) => value.trim().toLocaleLowerCase()
const parseBooleanNumber = (value: string | undefined): boolean | null => {
  if (value == null || value.trim() === '') return null
  const number = Number.parseInt(value.trim(), 10)
  if (Number.isNaN(number)) return null
  return number !== 0
}

const parseInlineBold = (value: string, fallback: number | boolean | null): number | boolean | null => {
  if (value === '') return fallback
  const number = Number.parseInt(value, 10)
  if (Number.isNaN(number)) return fallback
  if (number === 0) return false
  if (number === 1 || number === -1) return true
  return number
}

export function splitAssFields(value: string, count: number): string[] {
  if (count <= 1) return [value]
  const fields: string[] = []
  let start = 0
  for (let index = 0; index < value.length && fields.length < count - 1; index += 1) {
    if (value[index] === ',') {
      fields.push(value.slice(start, index))
      start = index + 1
    }
  }
  fields.push(value.slice(start))
  while (fields.length < count) fields.push('')
  return fields
}

function rowFromFormat(format: string[], value: string): Record<string, string> {
  const fields = splitAssFields(value, format.length)
  return Object.fromEntries(format.map((name, index) => [normalizedKey(name), fields[index]?.trim() ?? '']))
}

function parseFontName(rawName: string) {
  const cleaned = rawName.trim()
  return cleaned.startsWith('@')
    ? { name: cleaned.slice(1).trim(), vertical: true }
    : { name: cleaned, vertical: false }
}

function requestId(name: string, vertical: boolean, bold: number | boolean | null, italic: boolean | null) {
  const descriptor = `${normalizedKey(name)}\u0000${vertical ? 1 : 0}\u0000${String(bold)}\u0000${String(italic)}`
  let hash = 2166136261
  for (let index = 0; index < descriptor.length; index += 1) {
    hash ^= descriptor.charCodeAt(index)
    hash = Math.imul(hash, 16777619)
  }
  return `font-${(hash >>> 0).toString(36)}`
}

function styleFromRow(row: Record<string, string>): StyleDefinition | null {
  const name = row.name?.trim()
  const fontName = row.fontname?.trim()
  if (!name || !fontName) return null
  return {
    name,
    fontName,
    bold: parseBooleanNumber(row.bold),
    italic: parseBooleanNumber(row.italic),
  }
}

function copyStyle(style: StyleDefinition): RunState {
  return { ...style, drawing: 0 }
}

function applyOverride(block: string, state: RunState, baseStyle: StyleDefinition, styles: Map<string, StyleDefinition>) {
  for (const rawTag of block.split('\\').slice(1)) {
    const tag = rawTag.trim()
    let command = ''
    let argument = ''
    if (/^fn/i.test(tag)) {
      command = 'fn'; argument = tag.slice(2).trim()
    } else if (/^r/i.test(tag)) {
      command = 'r'; argument = tag.slice(1).trim()
    } else if (/^b(?:\s*-?\d+)?\s*$/i.test(tag)) {
      command = 'b'; argument = tag.slice(1).trim()
    } else if (/^i(?:\s*-?\d+)?\s*$/i.test(tag)) {
      command = 'i'; argument = tag.slice(1).trim()
    } else if (/^p(?:\s*-?\d+)?\s*$/i.test(tag)) {
      command = 'p'; argument = tag.slice(1).trim()
    } else {
      continue
    }
    if (command === 'fn') {
      state.fontName = argument || baseStyle.fontName
    } else if (command === 'r') {
      const resetStyle = argument ? styles.get(normalizedKey(argument)) : baseStyle
      if (resetStyle) {
        state.name = resetStyle.name
        state.fontName = resetStyle.fontName
        state.bold = resetStyle.bold
        state.italic = resetStyle.italic
        state.drawing = 0
      }
    } else if (command === 'b') {
      state.bold = parseInlineBold(argument, baseStyle.bold)
    } else if (command === 'i') {
      state.italic = argument === '' ? baseStyle.italic : parseBooleanNumber(argument)
    } else if (command === 'p') {
      const drawing = Number.parseInt(argument, 10)
      state.drawing = Number.isNaN(drawing) ? 0 : drawing
    }
  }
}

function addCharacter(
  character: string,
  state: RunState,
  fileName: string,
  line: number,
  text: string,
  usages: Map<string, UsageAccumulator>,
) {
  if (state.drawing > 0 || character === '\r' || character === '\n') return
  const font = parseFontName(state.fontName)
  if (!font.name) return
  const key = `${normalizedKey(font.name)}\u0000${font.vertical}\u0000${String(state.bold)}\u0000${String(state.italic)}`
  let usage = usages.get(key)
  if (!usage) {
    usage = {
      ...font,
      bold: state.bold,
      italic: state.italic,
      codepoints: new Set(),
      lines: new Map(),
    }
    usages.set(key, usage)
  }
  const codepoint = character.codePointAt(0)
  if (codepoint != null) usage.codepoints.add(codepoint)
  const lineKey = `${fileName}\u0000${line}`
  usage.lines.set(lineKey, { file: fileName, line, text })
}

function scanDialogueText(
  text: string,
  baseStyle: StyleDefinition,
  styles: Map<string, StyleDefinition>,
  fileName: string,
  line: number,
  usages: Map<string, UsageAccumulator>,
) {
  const state = copyStyle(baseStyle)
  for (let index = 0; index < text.length;) {
    if (text[index] === '{') {
      const end = text.indexOf('}', index + 1)
      if (end !== -1) {
        const inner = text.slice(index + 1, end)
        if (/^\s*\\/.test(inner)) {
          applyOverride(inner, state, baseStyle, styles)
          index = end + 1
          continue
        }
      }
    }
    if (text[index] === '\\' && index + 1 < text.length) {
      const escape = text[index + 1]
      if (escape === 'N' || escape === 'n') {
        index += 2
        continue
      }
      if (escape === 'h') {
        addCharacter(' ', state, fileName, line, text, usages)
        index += 2
        continue
      }
      if (escape === '{' || escape === '}' || escape === '\\') {
        addCharacter(escape, state, fileName, line, text, usages)
        index += 2
        continue
      }
    }
    const codepoint = text.codePointAt(index)
    if (codepoint == null) break
    const character = String.fromCodePoint(codepoint)
    addCharacter(character, state, fileName, line, text, usages)
    index += character.length
  }
}

export function parseAss(text: string, fileName = 'subtitle.ass'): ParsedSubtitle {
  if (!text.trim()) throw new Error('字幕文件为空')
  const lines = text.replace(/^\uFEFF/, '').split(/\r\n|\n|\r/)
  const styles = new Map<string, StyleDefinition>()
  const usages = new Map<string, UsageAccumulator>()
  const warnings: string[] = []
  let section = ''
  let styleFormat: string[] | null = null
  let eventFormat: string[] | null = null
  let hasRecognizedSection = false
  let hasEmbeddedFonts = false
  let dialogueCount = 0

  for (let index = 0; index < lines.length; index += 1) {
    const rawLine = lines[index]
    const trimmed = rawLine.trim()
    const sectionMatch = trimmed.match(/^\[([^\]]+)]$/)
    if (sectionMatch) {
      section = normalizedKey(sectionMatch[1])
      hasRecognizedSection ||= ['v4+ styles', 'v4 styles', 'events', 'script info'].includes(section)
      if (section === 'fonts') hasEmbeddedFonts = true
      continue
    }
    if (!trimmed || trimmed.startsWith(';')) continue
    const colon = rawLine.indexOf(':')
    if (colon < 0) continue
    const kind = normalizedKey(rawLine.slice(0, colon))
    const value = rawLine.slice(colon + 1).trimStart()

    if (section === 'v4+ styles' || section === 'v4 styles') {
      if (kind === 'format') {
        styleFormat = value.split(',').map((field) => field.trim())
      } else if (kind === 'style') {
        const defaultFormat = section === 'v4 styles' ? DEFAULT_STYLE_FORMAT_V4 : DEFAULT_STYLE_FORMAT_V4_PLUS
        const style = styleFromRow(rowFromFormat(styleFormat ?? defaultFormat, value))
        if (style) styles.set(normalizedKey(style.name), style)
      }
      continue
    }

    if (section === 'events') {
      if (kind === 'format') {
        eventFormat = value.split(',').map((field) => field.trim())
      } else if (kind === 'dialogue') {
        dialogueCount += 1
        const row = rowFromFormat(eventFormat ?? DEFAULT_EVENT_FORMAT, value)
        const styleName = row.style || 'Default'
        const baseStyle = styles.get(normalizedKey(styleName))
        if (!baseStyle) {
          warnings.push(`第 ${index + 1} 行引用了未定义样式“${styleName}”，已跳过。`)
          continue
        }
        scanDialogueText(row.text ?? '', baseStyle, styles, fileName, index + 1, usages)
      }
    }
  }

  if (!hasRecognizedSection) throw new Error('未找到有效的 ASS / SSA 区段')
  if (!styles.size) warnings.push('没有读取到任何有效样式。')
  if (!dialogueCount) warnings.push('没有读取到 Dialogue 对话行。')
  if (hasEmbeddedFonts) warnings.push('检测到 [Fonts] 内嵌字体区段；首版不会解码或上传这些附件。')

  const mappedUsages: LocalFontUsage[] = [...usages.values()].map((usage) => ({
    id: requestId(usage.name, usage.vertical, usage.bold, usage.italic),
    name: usage.name,
    vertical: usage.vertical,
    bold: usage.bold,
    italic: usage.italic,
    required_codepoints: [...usage.codepoints].sort((a, b) => a - b),
    files: [...new Set([...usage.lines.values()].map((line) => line.file))],
    lines: [...usage.lines.values()],
  }))

  return { fileName, usages: mappedUsages, warnings: [...new Set(warnings)], hasEmbeddedFonts, dialogueCount }
}

export function mergeUsages(subtitles: ParsedSubtitle[]): LocalFontUsage[] {
  const merged = new Map<string, LocalFontUsage>()
  for (const subtitle of subtitles) {
    for (const usage of subtitle.usages) {
      const key = `${normalizedKey(usage.name)}\u0000${usage.vertical}\u0000${String(usage.bold)}\u0000${String(usage.italic)}`
      const current = merged.get(key)
      if (!current) {
        merged.set(key, { ...usage, files: [...usage.files], lines: [...usage.lines], required_codepoints: [...usage.required_codepoints] })
        continue
      }
      current.files = [...new Set([...current.files, ...usage.files])]
      current.lines.push(...usage.lines.filter((line) => !current.lines.some((item) => item.file === line.file && item.line === line.line)))
      current.required_codepoints = [...new Set([...current.required_codepoints, ...usage.required_codepoints])].sort((a, b) => a - b)
    }
  }
  return [...merged.values()]
}

export function toFontRequests(usages: LocalFontUsage[]): FontRequest[] {
  return usages.map(({ id, name, vertical, bold, italic, required_codepoints }) => ({
    id, name, vertical, bold, italic, required_codepoints,
  }))
}
