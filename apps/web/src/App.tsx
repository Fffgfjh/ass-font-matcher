import { useCallback, useMemo, useRef, useState } from 'react'
import { requestMatches } from './api'
import { decodeSubtitle, SubtitleDecodeError } from './encoding'
import { mergeUsages, parseAss, toFontRequests } from './parser'
import type { FontMatch, LocalFontUsage, ManualEncoding, MatchStatus, ParsedSubtitle } from './types'

interface LocalFile {
  file: File
  buffer: ArrayBuffer
}

interface FailedFile extends LocalFile {
  message: string
}

const statusLabels: Record<MatchStatus, string> = {
  exact: '精确匹配', alias: '别名匹配', ambiguous: '需要选择', missing: '未找到',
}

const apiBaseInitial = () => localStorage.getItem('ass-font-api-base') ?? ''

function formatVariant(usage: LocalFontUsage) {
  const parts = []
  if (usage.vertical) parts.push('竖排')
  if (usage.bold === true) parts.push('粗体')
  if (usage.italic === true) parts.push('斜体')
  return parts.length ? parts.join(' · ') : '常规'
}

function codepointsPreview(codepoints: number[]) {
  const chars = codepoints.slice(0, 18).map((point) => String.fromCodePoint(point)).join('')
  return `${chars}${codepoints.length > 18 ? '…' : ''}`
}

function safeDownloadUrl(base: string, href: string) {
  if (/^https?:\/\//i.test(href)) return href
  return `${base.trim().replace(/\/+$/, '')}${href.startsWith('/') ? '' : '/'}${href}`
}

export function App() {
  const [subtitles, setSubtitles] = useState<ParsedSubtitle[]>([])
  const [failedFiles, setFailedFiles] = useState<FailedFile[]>([])
  const [matches, setMatches] = useState<FontMatch[]>([])
  const [apiBase, setApiBase] = useState(apiBaseInitial)
  const [isDragging, setIsDragging] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [showSettings, setShowSettings] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const abortRef = useRef<AbortController | null>(null)
  const usages = useMemo(() => mergeUsages(subtitles), [subtitles])
  const matchById = useMemo(() => new Map(matches.map((match) => [match.id, match])), [matches])

  const parseFiles = useCallback(async (files: File[]) => {
    const validFiles = files.filter((file) => /\.(ass|ssa)$/i.test(file.name))
    if (!validFiles.length) {
      setError('请选择 .ass 或 .ssa 字幕文件。')
      return
    }
    abortRef.current?.abort()
    setLoading(true)
    setError('')
    setMatches([])
    const parsed: ParsedSubtitle[] = []
    const failed: FailedFile[] = []
    for (const file of validFiles) {
      const buffer = await file.arrayBuffer()
      try {
        const decoded = decodeSubtitle(buffer)
        parsed.push(parseAss(decoded.text, file.name))
      } catch (reason) {
        failed.push({ file, buffer, message: reason instanceof Error ? reason.message : '文件解析失败' })
      }
    }
    setSubtitles(parsed)
    setFailedFiles(failed)
    setLoading(false)
  }, [])

  const retryEncoding = useCallback((encoding: ManualEncoding) => {
    const recovered: ParsedSubtitle[] = []
    const remaining: FailedFile[] = []
    for (const failed of failedFiles) {
      try {
        recovered.push(parseAss(decodeSubtitle(failed.buffer, encoding).text, failed.file.name))
      } catch (reason) {
        remaining.push({ ...failed, message: reason instanceof Error ? reason.message : '文件解析失败' })
      }
    }
    setSubtitles((current) => [...current, ...recovered])
    setFailedFiles(remaining)
    setMatches([])
    if (!recovered.length) setError(`没有文件能以 ${encoding} 正确解析。`)
    else setError('')
  }, [failedFiles])

  const runMatch = useCallback(async () => {
    if (!usages.length) return
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setLoading(true)
    setError('')
    try {
      const response = await requestMatches(toFontRequests(usages), apiBase, controller.signal)
      setMatches(response.matches)
    } catch (reason) {
      if (!(reason instanceof DOMException && reason.name === 'AbortError')) {
        setError(reason instanceof Error ? reason.message : '无法连接字体服务')
      }
    } finally {
      setLoading(false)
    }
  }, [apiBase, usages])

  const clear = () => {
    abortRef.current?.abort()
    setSubtitles([])
    setFailedFiles([])
    setMatches([])
    setError('')
    if (inputRef.current) inputRef.current.value = ''
  }

  const saveApiBase = (value: string) => {
    setApiBase(value)
    localStorage.setItem('ass-font-api-base', value)
    setMatches([])
  }

  const stats = useMemo(() => matches.reduce<Record<MatchStatus, number>>((all, match) => {
    all[match.status] += 1
    return all
  }, { exact: 0, alias: 0, ambiguous: 0, missing: 0 }), [matches])

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="字巡首页">
          <span className="brand-mark">字</span>
          <span><strong>字巡</strong><small>ASS Font Matcher</small></span>
        </a>
        <button className="icon-button" type="button" onClick={() => setShowSettings((value) => !value)} aria-expanded={showSettings}>
          <span aria-hidden="true">⚙</span> 服务设置
        </button>
      </header>

      {showSettings && (
        <aside className="settings-panel" aria-label="服务设置">
          <label htmlFor="api-base">字体服务地址</label>
          <div className="settings-row">
            <input id="api-base" value={apiBase} placeholder="留空使用当前网站" onChange={(event) => saveApiBase(event.target.value)} />
            <button type="button" className="text-button" onClick={() => saveApiBase('')}>恢复同源</button>
          </div>
          <p>示例：https://fonts.example.com。更改后需要重新匹配。</p>
        </aside>
      )}

      <main>
        <section className="hero">
          <div className="eyebrow"><span /> 私有字体库检索</div>
          <h1>字幕缺什么字体，<br /><em>拖进来就知道。</em></h1>
          <p className="hero-copy">解析 ASS / SSA 的实际对白、内联样式和所需字符，在你的字体库中精确匹配，并直接下载。</p>
        </section>

        <section
          className={`dropzone ${isDragging ? 'is-dragging' : ''}`}
          onDragEnter={(event) => { event.preventDefault(); setIsDragging(true) }}
          onDragOver={(event) => event.preventDefault()}
          onDragLeave={(event) => { if (event.currentTarget === event.target) setIsDragging(false) }}
          onDrop={(event) => {
            event.preventDefault()
            setIsDragging(false)
            void parseFiles([...event.dataTransfer.files])
          }}
        >
          <input
            ref={inputRef}
            id="subtitle-input"
            type="file"
            accept=".ass,.ssa,text/x-ssa,text/x-ass"
            multiple
            onChange={(event) => void parseFiles([...event.target.files ?? []])}
          />
          <label htmlFor="subtitle-input">
            <span className="upload-symbol" aria-hidden="true">↥</span>
            <strong>拖入字幕文件</strong>
            <span>或点击选择 ASS / SSA，可一次选择多个</span>
          </label>
          <div className="privacy-note"><span aria-hidden="true">◉</span> 字幕仅在本机浏览器中解析，不会上传正文或行号</div>
        </section>

        {error && <div className="notice error" role="alert"><strong>处理未完成</strong><span>{error}</span></div>}

        {failedFiles.length > 0 && (
          <section className="notice encoding" aria-label="编码选择">
            <div><strong>{failedFiles.length} 个文件无法自动解码</strong><span>{failedFiles.map((item) => `${item.file.name}：${item.message}`).join('；')}</span></div>
            <div className="encoding-buttons">
              <button type="button" onClick={() => retryEncoding('gb18030')}>GB18030</button>
              <button type="button" onClick={() => retryEncoding('big5')}>Big5</button>
              <button type="button" onClick={() => retryEncoding('shift_jis')}>Shift_JIS</button>
            </div>
          </section>
        )}

        {(subtitles.length > 0 || loading) && (
          <section className="workspace">
            <div className="workspace-head">
              <div>
                <span className="section-number">01</span>
                <h2>解析结果</h2>
                <p>{subtitles.length} 个字幕 · {subtitles.reduce((sum, item) => sum + item.dialogueCount, 0)} 行对白 · {usages.length} 种字体变体</p>
              </div>
              <div className="actions">
                <button className="secondary-button" type="button" onClick={clear}>清空</button>
                <button className="primary-button" type="button" onClick={() => void runMatch()} disabled={!usages.length || loading}>
                  {loading ? <><span className="spinner" /> 正在处理</> : matches.length ? '重新匹配' : '开始匹配'}
                </button>
              </div>
            </div>

            {subtitles.flatMap((item) => item.warnings.map((warning) => `${item.fileName}：${warning}`)).map((warning) => (
              <div className="inline-warning" key={warning}>△ {warning}</div>
            ))}

            {matches.length > 0 && (
              <div className="status-summary" aria-label="匹配概况">
                <span><i className="dot exact" />已匹配 <b>{stats.exact + stats.alias}</b></span>
                <span><i className="dot ambiguous" />需确认 <b>{stats.ambiguous}</b></span>
                <span><i className="dot missing" />未找到 <b>{stats.missing}</b></span>
              </div>
            )}

            <div className="font-list">
              {usages.map((usage, index) => (
                <FontRow key={usage.id} usage={usage} match={matchById.get(usage.id)} apiBase={apiBase} index={index} />
              ))}
              {!loading && usages.length === 0 && <div className="empty-state">没有在实际 Dialogue 对话中找到可匹配的字体。</div>}
            </div>
          </section>
        )}
      </main>

      <footer><span>字巡 · 本地解析，私有检索</span><span>支持 ASS / SSA · UTF-8 / UTF-16 / 常见东亚编码</span></footer>
    </div>
  )
}

function FontRow({ usage, match, apiBase, index }: { usage: LocalFontUsage; match?: FontMatch; apiBase: string; index: number }) {
  const [expanded, setExpanded] = useState(false)
  const missingText = match?.missing_codepoints.length ? codepointsPreview(match.missing_codepoints) : ''
  const downloadHref = match?.download_href ? safeDownloadUrl(apiBase, match.download_href) : undefined
  return (
    <article className="font-row" style={{ '--row-delay': `${Math.min(index, 8) * 35}ms` } as React.CSSProperties}>
      <div className="font-main">
        <div className="font-identity">
          <span className="font-glyph">Aa</span>
          <div><h3>{usage.vertical && <span className="vertical-prefix">@</span>}{usage.name}</h3><p>{formatVariant(usage)} · {usage.required_codepoints.length} 个所需字符 · {usage.lines.length} 行</p></div>
        </div>
        <div className="font-result">
          {match ? <span className={`status-chip ${match.status}`}><i />{statusLabels[match.status]}</span> : <span className="status-chip pending"><i />等待匹配</span>}
          {match?.coverage != null && <span className="coverage">覆盖率 {Math.round(match.coverage * 100)}%</span>}
        </div>
        <div className="font-actions">
          {downloadHref && <a className="download-button" href={downloadHref}>下载字体 <span aria-hidden="true">↓</span></a>}
          <button className="expand-button" type="button" aria-label="查看本地使用详情" aria-expanded={expanded} onClick={() => setExpanded((value) => !value)}>⌄</button>
        </div>
      </div>
      {expanded && (
        <div className="font-detail">
          <div>
            <h4>本地使用位置</h4>
            <ul>{usage.lines.slice(0, 12).map((line) => <li key={`${line.file}-${line.line}`}><b>{line.file}:{line.line}</b><span>{line.text}</span></li>)}</ul>
            {usage.lines.length > 12 && <p>另有 {usage.lines.length - 12} 行未展开</p>}
          </div>
          <div>
            <h4>匹配信息</h4>
            {match?.matched_name && <p>库内名称：{match.matched_name}</p>}
            {missingText && <p className="missing-glyphs">缺少 {match!.missing_codepoints.length} 字：<span>{missingText}</span></p>}
            {match?.candidates.length ? <ul>{match.candidates.map((candidate) => (
              <li key={candidate.face_id}><b>{candidate.display_name}</b>{candidate.version && <span>{candidate.version}</span>}{candidate.download_href && <a href={safeDownloadUrl(apiBase, candidate.download_href)}>下载候选</a>}</li>
            ))}</ul> : !match && <p>开始匹配后显示字体库结果。</p>}
            {match?.warnings.map((warning) => <p className="warning-text" key={warning}>△ {warning}</p>)}
          </div>
        </div>
      )}
    </article>
  )
}
