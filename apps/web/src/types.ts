export type MatchStatus = 'exact' | 'alias' | 'ambiguous' | 'missing'

export interface FontRequest {
  id: string
  name: string
  vertical: boolean
  bold: number | boolean | null
  italic: boolean | null
  required_codepoints: number[]
}

export interface LocalFontUsage extends FontRequest {
  files: string[]
  lines: Array<{ file: string; line: number; text: string }>
}

export interface MatchCandidate {
  face_id: number
  asset_id: string
  display_name: string
  version?: string
  coverage?: number
  download_href?: string
}

export interface FontMatch {
  id: string
  name: string
  status: MatchStatus
  matched_name?: string
  coverage?: number
  missing_codepoints: number[]
  download_href?: string
  candidates: MatchCandidate[]
  warnings: string[]
}

export interface MatchResponse {
  schema_version: 1
  matches: FontMatch[]
}

export interface ParsedSubtitle {
  fileName: string
  usages: LocalFontUsage[]
  warnings: string[]
  hasEmbeddedFonts: boolean
  dialogueCount: number
}

export type ManualEncoding = 'gb18030' | 'big5' | 'shift_jis'
export type DetectedEncoding = 'utf-8' | 'utf-16le' | 'utf-16be' | ManualEncoding
