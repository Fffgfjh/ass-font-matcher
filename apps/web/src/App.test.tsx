import { cleanup, screen } from '@testing-library/react'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from './App'

const makeSubtitle = (dialogue: string) => `[Script Info]
Title: privacy test

[V4+ Styles]
Format: Name, Fontname, Fontsize, Bold, Italic
Style: Default,Source Han Sans,40,-1,0

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,${dialogue}`

function subtitleFile(contents: string, name = 'private.ass') {
  const file = new File([contents], name, { type: 'text/x-ass' })
  Object.defineProperty(file, 'arrayBuffer', {
    configurable: true,
    value: async () => new TextEncoder().encode(contents).buffer,
  })
  return file
}

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.restoreAllMocks()
})

describe('App integration', () => {
  it('keeps dialogue and line metadata local while showing matched download', async () => {
    const privateDialogue = '绝不上传这句正文'
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (_input, init) => {
      const request = JSON.parse(String(init?.body))
      return new Response(JSON.stringify({
        schema_version: 1,
        matches: [{
          id: request.requests[0].id,
          name: 'Source Han Sans',
          status: 'exact',
          matched_name: 'Source Han Sans SC Bold',
          coverage: 1,
          missing_codepoints: [],
          download_href: '/api/v1/assets/7/download',
          candidates: [],
          warnings: [],
        }],
      }), { status: 200, headers: { 'Content-Type': 'application/json' } })
    })
    const user = userEvent.setup()
    render(<App />)

    const input = document.querySelector<HTMLInputElement>('#subtitle-input')
    expect(input).not.toBeNull()
    await user.upload(input!, subtitleFile(makeSubtitle(privateDialogue)))
    expect(await screen.findByText(/1 个字幕 · 1 行对白/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '开始匹配' }))
    await screen.findByText('精确匹配')
    expect(screen.getByRole('link', { name: /下载字体/ })).toHaveAttribute('href', '/api/v1/assets/7/download')

    expect(fetchMock).toHaveBeenCalledOnce()
    const init = fetchMock.mock.calls[0][1] as RequestInit
    const body = JSON.parse(String(init.body))
    expect(body.schema_version).toBe(1)
    expect(body.requests).toHaveLength(1)
    expect(Object.keys(body.requests[0]).sort()).toEqual([
      'bold', 'id', 'italic', 'name', 'required_codepoints', 'vertical',
    ])
    expect(body.requests[0]).toMatchObject({ name: 'Source Han Sans', bold: true, italic: false, vertical: false })
    expect(body.requests[0].required_codepoints).toEqual(expect.arrayContaining([...privateDialogue].map((character) => character.codePointAt(0))))
    expect(JSON.stringify(body)).not.toContain(privateDialogue)
    expect(JSON.stringify(body)).not.toContain('private.ass')
    expect(JSON.stringify(body)).not.toContain('lines')
    expect(JSON.stringify(body)).not.toContain('text')
  })

  it('shows a clear empty state when no actual Dialogue uses a font', async () => {
    const user = userEvent.setup()
    render(<App />)
    const input = document.querySelector<HTMLInputElement>('#subtitle-input')
    await user.upload(input!, subtitleFile(makeSubtitle('').replace(/^Dialogue:.*$/m, 'Comment: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,only a comment'), 'empty.ass'))
    expect(await screen.findByText('没有在实际 Dialogue 对话中找到可匹配的字体。')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '开始匹配' })).toBeDisabled()
  })
})
