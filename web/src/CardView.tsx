import { useState } from 'react'
import * as api from './api.ts'

const join = (...parts: (string | null | undefined)[]) => parts.filter(Boolean).join(' ')
const safe = (url: string | null | undefined) => (url && /^https?:\/\//.test(url) ? url : undefined)
const won = (n: number | null | undefined) => (n == null ? '' : `${n.toLocaleString('ko-KR')}원`)

/** 종류마다 항목의 이름이 조금씩 달라, 있는 것만 골라 한 줄로 적는다 */
function words(item: api.Item) {
  const name = item.name || item.title || item.text
  return join(
    item.when ?? item.date,
    item.time,
    name,
    item.value,
    won(item.amount),
    item.place,
    item.due && `(${item.due}까지)`,
  )
}

/** 답 아래에 붙는 자료 */
export function CardView({ card, onConfirm }: { card: api.Card; onConfirm?: () => void }) {
  const [gone, setGone] = useState<string[]>([])
  const [error, setError] = useState('')
  const link = safe(card.url)
  // 여러 개 가운데 고르라고 한 목록에서는 누르면 바로 한다
  const pick = card.removable
    ? { label: '지우기', run: (line: string) => api.remove('schedule', line) }
    : card.kind === 'todos'
      ? { label: '끝냄', run: (line: string) => api.finish(line) }
      : null

  async function choose(line: string) {
    setError('')
    try {
      await pick?.run(line)
      setGone((all) => [...all, line])
    } catch (e) {
      setError(e instanceof api.ApiError ? e.message : '잘 안 됐어. 다시 해 줘.')
    }
  }

  return (
    <section aria-label={card.title} className="mt-2 border-2 border-line px-3 py-2">
      <h2 className="text-soft">{card.title}</h2>
      {(card.detail || card.text) && <p className="break-words">{card.detail || card.text}</p>}
      {card.sky && (
        <p>
          {card.sky}, {card.low}~{card.high}도, 비 {card.rain}%
        </p>
      )}
      {!!card.items?.length && (
        <ul>
          {card.items.map((item, i) => {
            const href = safe(item.url)
            const line = item.line
            const done = !!line && gone.includes(line)
            return (
              <li key={i} className="flex items-center justify-between gap-3">
                {href ? (
                  <a href={href} target="_blank" rel="noreferrer" className="min-h-6 min-w-0 break-words underline">
                    {words(item)}
                  </a>
                ) : (
                  <span className={`min-w-0 break-words ${done ? 'line-through' : ''}`}>{words(item)}</span>
                )}
                {pick && line && !item.done && (
                  <button
                    type="button"
                    disabled={done}
                    aria-label={`${words(item)} ${pick.label}`}
                    onClick={() => void choose(line)}
                    className="min-h-11 shrink-0 px-2 text-soft underline disabled:no-underline"
                  >
                    {done ? '했어' : pick.label}
                  </button>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {error && <p role="alert">{error}</p>}
      {link && (
        <a href={link} target="_blank" rel="noreferrer" className="inline-block min-h-11 content-center underline">
          지도·링크 열기
        </a>
      )}
      {card.kind === 'confirm' && onConfirm && (
        <button type="button" onClick={onConfirm} className="mt-2 min-h-11 border-2 border-ink px-5">
          응, 맞아
        </button>
      )}
    </section>
  )
}
