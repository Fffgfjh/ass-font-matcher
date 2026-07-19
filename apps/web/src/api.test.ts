import { afterEach, describe, expect, it, vi } from 'vitest'
import { requestMatches } from './api'

afterEach(() => vi.restoreAllMocks())

describe('match API', () => {
  it('sends the v1 privacy-safe contract', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ schema_version: 1, matches: [] }), { status: 200 }))
    await requestMatches([{ id: 'a', name: 'Font', vertical: false, bold: null, italic: null, required_codepoints: [65] }], '')
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/matches', expect.objectContaining({ method: 'POST' }))
    const body = JSON.parse(String((fetchMock.mock.calls[0][1] as RequestInit).body))
    expect(body).toEqual({ schema_version: 1, requests: [{ id: 'a', name: 'Font', vertical: false, bold: null, italic: null, required_codepoints: [65] }] })
    expect(JSON.stringify(body)).not.toContain('line')
  })

  it('rejects incompatible service responses', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 200 }))
    await expect(requestMatches([], '')).rejects.toThrow('不兼容')
  })
})
