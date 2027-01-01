import { useState } from 'react'
import * as api from './api.ts'
import { CardView } from './CardView.tsx'
import { Part, Row, button, field } from './ui.tsx'
import { useLoad } from './useLoad.ts'
import { until } from './words.ts'

const join = (...parts: (string | null | undefined | false)[]) => parts.filter(Boolean).join(' ')

/** 일정, 할 일, 알림, 출조를 보고 고친다 */
export function TodayView() {
  const { data, error, run } = useLoad(api.today)
  const [todo, setTodo] = useState('')
  const [due, setDue] = useState('')
  const [name, setName] = useState('')
  const [date, setDate] = useState('')
  const [time, setTime] = useState('')
  const [place, setPlace] = useState('')
  const [yearly, setYearly] = useState('')

  if (!data) return <p role="status">{error || '불러오는 중'}</p>
  const open = data.todos.filter((t) => !t.done)
  // 되풀이하는 일정은 가장 가까운 것만 보인다
  const events = data.events.filter((e, i, all) => all.findIndex((x) => x.line === e.line) === i)
  return (
    <>
      {error && <p role="alert">{error}</p>}
      {data.weather && <CardView card={data.weather} />}

      <Part title="일정">
        {events.length ? (
          <ul>
            {events.slice(0, 30).map((e, i) => (
              <Row
                key={i}
                words={join(
                  e.when,
                  e.time,
                  e.name,
                  e.lunar && '(음력)',
                  e.repeat && !e.yearly && `(${e.repeat})`,
                  e.place && `· ${e.place}`,
                  e.memo && `· ${e.memo}`,
                )}
                onRemove={() => void run(() => api.remove('schedule', e.line ?? ''))}
              />
            ))}
          </ul>
        ) : (
          <p>잡힌 일정이 없어.</p>
        )}
        {!!data.bad_lines.length && <p role="alert">일정 문서의 {data.bad_lines.join(', ')}번째 줄을 읽지 못했어.</p>}
        <details className="mt-2">
          <summary className="min-h-11 content-center">일정 넣기</summary>
          <form
            className="grid gap-2"
            onSubmit={async (e) => {
              e.preventDefault()
              const done = await run(() =>
                yearly
                  ? api.addEvent('anniversary', { name, month_day: date.slice(5), calendar: yearly })
                  : api.addEvent('event', { name, date, time, place }),
              )
              if (done) [setName, setDate, setTime, setPlace].forEach((set) => set(''))
            }}
          >
            <label>
              이름
              <input required value={name} onChange={(e) => setName(e.target.value)} className={field} />
            </label>
            <label>
              날짜
              <input required type="date" value={date} onChange={(e) => setDate(e.target.value)} className={field} />
            </label>
            {!yearly && (
              <label>
                장소(적으면 나갈 때를 알려 줄게)
                <input value={place} onChange={(e) => setPlace(e.target.value)} className={field} />
              </label>
            )}
            {!yearly && (
              <label>
                시각(없으면 비워 둬)
                <input type="time" value={time} onChange={(e) => setTime(e.target.value)} className={field} />
              </label>
            )}
            <fieldset className="flex flex-wrap gap-x-4">
              <legend>종류</legend>
              {[
                ['', '한 번'],
                ['양력', '해마다(양력)'],
                ['음력', '해마다(음력)'],
              ].map(([value, label]) => (
                <label key={label} className="flex min-h-11 items-center gap-2">
                  <input
                    type="radio"
                    name="yearly"
                    checked={yearly === value}
                    onChange={() => setYearly(value)}
                    className="size-5 accent-ink"
                  />
                  {label}
                </label>
              ))}
            </fieldset>
            {yearly === '음력' && <p>음력 월과 일을 그대로 골라 줘. 연도는 쓰지 않아.</p>}
            <button type="submit" className={button}>
              넣기
            </button>
          </form>
        </details>
      </Part>

      <Part title="할 일">
        {open.length ? (
          <ul>
            {open.map((t) => (
              <li key={t.line} className="flex items-center justify-between gap-3">
                <label className="flex min-h-11 min-w-0 flex-1 items-center gap-3">
                  <input
                    type="checkbox"
                    checked={false}
                    onChange={() => void run(() => api.finish(t.line ?? ''))}
                    className="size-6 shrink-0 accent-ink"
                  />
                  <span className="min-w-0 break-words">{join(t.text, until(t.due))}</span>
                </label>
                <button
                  type="button"
                  aria-label={`${t.text} 지우기`}
                  onClick={() => void run(() => api.remove('todos', t.line ?? ''))}
                  className="min-h-11 px-2 text-soft underline"
                >
                  지우기
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p>남은 할 일이 없어.</p>
        )}
        <form
          className="mt-2 flex flex-wrap gap-2"
          onSubmit={async (e) => {
            e.preventDefault()
            if (await run(() => api.addTodo(todo, due))) [setTodo, setDue].forEach((set) => set(''))
          }}
        >
          <input
            required
            aria-label="할 일"
            placeholder="할 일"
            value={todo}
            onChange={(e) => setTodo(e.target.value)}
            className={`${field} min-w-40 flex-1 placeholder:text-soft`}
          />
          <input
            type="date"
            aria-label="기한(없으면 비워 둬)"
            value={due}
            onChange={(e) => setDue(e.target.value)}
            className={`${field} w-40!`}
          />
          <button type="submit" className={button}>
            넣기
          </button>
        </form>
      </Part>

      {!!data.reminders.length && (
        <Part title="알림">
          <ul>
            {data.reminders.map((r) => (
              <Row
                key={r.id}
                words={join(r.when, r.text, r.repeat && `(${r.repeat})`)}
                onRemove={() => void run(() => api.dropReminder(r.id ?? 0))}
              />
            ))}
          </ul>
        </Part>
      )}
      {!!data.trips.length && (
        <Part title="출조">
          <ul>
            {data.trips.map((t, i) => (
              <Row key={i} words={join(t.when, t.time, t.place, t.name)} />
            ))}
          </ul>
        </Part>
      )}
    </>
  )
}
