import { useState } from 'react'
import * as api from './api.ts'
import { Part, Row, button, field } from './ui.tsx'
import { told, useLoad } from './useLoad.ts'

const won = (n: number | null | undefined) => `${(n ?? 0).toLocaleString('ko-KR')}원`

/** 덕배가 기억하는 것과 말로 적은 기록. 잘못된 것은 바로 지운다 */
export function RecordsView() {
  const { data, error, run } = useLoad(api.records)
  if (!data) return <p role="status">{error || '불러오는 중'}</p>
  const { memory, money, health } = data
  return (
    <>
      {error && <p role="alert">{error}</p>}
      <Part title="기억하는 것">
        {memory.length ? (
          <ul>
            {memory.map((m) => (
              <Row
                key={m.line}
                words={`${m.text} (${m.name})`}
                onRemove={() => void run(() => api.remove('memory', m.line ?? ''))}
              />
            ))}
          </ul>
        ) : (
          <p>아직 기억한 것이 없어. 말하다 보면 내가 골라서 적어 둘게.</p>
        )}
      </Part>
      <Part title={money.title}>
        {money.items?.length ? (
          <>
            <p className="text-2xl">{won(money.total)}</p>
            <p className="text-soft">{money.groups?.map((g) => `${g.name} ${won(g.amount)}`).join(' · ')}</p>
            <ul>
              {[...money.items].reverse().map((m, i) => (
                <Row
                  key={i}
                  words={`${m.date?.slice(5)} ${m.name} ${won(m.amount)}`}
                  onRemove={() => void run(() => api.remove('money', m.line ?? ''))}
                />
              ))}
            </ul>
          </>
        ) : (
          <p>"점심 9천 원"처럼 말하면 적어 둘게.</p>
        )}
      </Part>
      <Part title={health.title}>
        {health.items?.length ? (
          <ul>
            {[...health.items].reverse().map((h, i) => (
              <Row
                key={i}
                words={`${h.date?.slice(5)} ${h.name} ${h.value}`}
                onRemove={() => void run(() => api.remove('health', h.line ?? ''))}
              />
            ))}
          </ul>
        ) : (
          <p>"30분 걸었어"처럼 말하면 적어 둘게.</p>
        )}
      </Part>
      <Talks />
    </>
  )
}

/** 지난 대화를 찾고 지운다 */
function Talks() {
  const [find, setFind] = useState('')
  const [found, setFound] = useState<api.Message[] | null>(null)
  const [error, setError] = useState('')

  async function run(work: () => Promise<api.Message[]>) {
    try {
      setFound(await work())
      setError('')
    } catch (e) {
      setError(told(e))
    }
  }

  return (
    <Part title="지난 대화">
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          void run(() => api.history(find.trim()))
        }}
      >
        <input
          type="search"
          aria-label="찾을 말"
          placeholder="찾을 말"
          value={find}
          onChange={(e) => setFind(e.target.value)}
          className={`${field} flex-1 placeholder:text-soft`}
        />
        <button type="submit" className={button}>
          찾기
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      <p role="status">{found && `${found.length}개 찾았어`}</p>
      <ul>
        {found &&
          [...found].reverse().map((m) => (
            <Row
              key={m.id}
              words={`${m.created?.slice(5, 10) ?? ''} ${m.role === 'user' ? '나' : '덕배'}: ${m.text}`}
              onRemove={() =>
                void run(async () => {
                  await api.forget(m.id)
                  return found.filter((x) => x.id !== m.id)
                })
              }
            />
          ))}
      </ul>
    </Part>
  )
}
