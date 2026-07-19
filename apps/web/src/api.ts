import type { FontRequest, MatchResponse } from './types'

const cleanBase = (base: string) => base.trim().replace(/\/+$/, '')

export async function requestMatches(requests: FontRequest[], apiBase: string, signal?: AbortSignal): Promise<MatchResponse> {
  const response = await fetch(`${cleanBase(apiBase)}/api/v1/matches`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ schema_version: 1, requests }),
    signal,
  })
  let payload: unknown
  try {
    payload = await response.json()
  } catch {
    throw new Error(`字体服务返回了无法解析的响应（HTTP ${response.status}）`)
  }
  if (!response.ok) {
    const message = typeof payload === 'object' && payload && 'detail' in payload
      ? String((payload as { detail: unknown }).detail)
      : `字体服务请求失败（HTTP ${response.status}）`
    throw new Error(message)
  }
  if (!isMatchResponse(payload)) throw new Error('字体服务响应格式不兼容')
  return payload
}

function isMatchResponse(value: unknown): value is MatchResponse {
  if (!value || typeof value !== 'object') return false
  const response = value as Partial<MatchResponse>
  return response.schema_version === 1 && Array.isArray(response.matches) && response.matches.every((match) => (
    match && typeof match.id === 'string' && typeof match.name === 'string' &&
    ['exact', 'alias', 'ambiguous', 'missing'].includes(match.status) &&
    Array.isArray(match.missing_codepoints) && Array.isArray(match.candidates) && Array.isArray(match.warnings)
  ))
}
