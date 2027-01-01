import type { ReactNode } from 'react'

export const button = 'min-h-11 border-2 border-line px-4'
export const field = 'min-h-11 w-full border-2 border-line bg-ground px-3 [color-scheme:dark]'

export function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="mt-6">
      <h2 className="mb-2 text-soft">{title}</h2>
      {children}
    </section>
  )
}

/** 지울 수 있는 한 줄 */
export function Row({ words, onRemove }: { words: string; onRemove?: () => void }) {
  return (
    <li className="flex items-center justify-between gap-3">
      <span className="min-w-0 py-2 break-words">{words}</span>
      {onRemove && (
        <button
          type="button"
          aria-label={`${words} 지우기`}
          onClick={onRemove}
          className="min-h-11 shrink-0 px-2 text-soft underline"
        >
          지우기
        </button>
      )}
    </li>
  )
}

/** 네이티브 화살표는 테두리에 붙으므로 직접 그리고 오른쪽을 비운다 */
export function Select({
  id,
  value,
  options,
  onChange,
}: {
  id: string
  value: string
  options: [string, string][]
  onChange: (v: string) => void
}) {
  return (
    <span className="relative block">
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={`${field} appearance-none pr-10 forced-colors:appearance-auto`}
      >
        {options.map(([v, name]) => (
          <option key={v} value={v}>
            {name}
          </option>
        ))}
      </select>
      <span
        aria-hidden="true"
        className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 forced-colors:hidden"
      >
        ▼
      </span>
    </span>
  )
}
