import type { Card } from './api.ts'

const join = (...parts: (string | null | undefined)[]) => parts.filter(Boolean).join(' ')
const safe = (url: string | null | undefined) => (url && /^https?:\/\//.test(url) ? url : undefined)

/** 답 아래에 붙는 자료. 종류마다 항목의 이름이 조금씩 달라 있는 것만 골라 적는다 */
export function CardView({ card, onConfirm }: { card: Card; onConfirm?: () => void }) {
  const link = safe(card.url)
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
            const words = join(item.when, item.time, item.name || item.title || item.text)
            const href = safe(item.url)
            return (
              <li key={i} className="break-words">
                {href ? (
                  <a href={href} target="_blank" rel="noreferrer" className="inline-block min-h-6 underline">
                    {words}
                  </a>
                ) : (
                  words
                )}
              </li>
            )
          })}
        </ul>
      )}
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
