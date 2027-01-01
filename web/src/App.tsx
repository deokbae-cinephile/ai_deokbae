import { useEffect, useRef, useState } from 'react'
import * as api from './api.ts'
import { CardView } from './CardView.tsx'
import { drawFace, type Mood } from './face.ts'
import { Player } from './player.ts'
import { record } from './recorder.ts'

const LABEL: Record<Mood, string> = {
  idle: '',
  listen: '듣고 있어',
  think: '생각 중이야',
  speak: '말하는 중',
  done: '다 했어',
  miss: '잘 못 들었어. 다시 말해 줘',
  sleep: '맥이랑 연결이 끊겼어',
}
const REACTION_MS = 2000 // 완료·못 알아들음은 잠깐 보이고 대기로 돌아감

type Line = { key: string; role: 'user' | 'assistant'; text: string; cards: api.Card[] }

const aborted = (e: unknown) => e instanceof DOMException && e.name === 'AbortError'
const micError = (e: unknown) =>
  e instanceof DOMException && (e.name === 'NotAllowedError' || e.name === 'NotFoundError')

export function App() {
  const [mood, setMood] = useState<Mood>('idle')
  const [notice, setNotice] = useState('')
  const [lines, setLines] = useState<Line[]>([])
  const [draft, setDraft] = useState('')
  const canvas = useRef<HTMLCanvasElement>(null)
  const face = useRef<ReturnType<typeof drawFace>>(null)
  const [player] = useState(() => new Player())
  const bottom = useRef<HTMLDivElement>(null)
  // 지금 하는 일. 새로 시작하거나 멈추면 앞의 것을 끊는다
  const work = useRef<{ stop: AbortController; finish: AbortController } | null>(null)
  const count = useRef(0)
  // 마지막으로 보인 확인 카드. "응"은 이 카드에 대한 대답이다
  const shown = useRef('')

  useEffect(() => {
    if (!canvas.current) return
    face.current = drawFace(canvas.current, player.level)
    return () => face.current?.stop()
  }, [player])

  useEffect(() => {
    face.current?.show(mood)
    if (mood !== 'done' && mood !== 'miss') return
    const timer = setTimeout(() => setMood('idle'), REACTION_MS)
    return () => clearTimeout(timer)
  }, [mood])

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: 'end' })
  }, [lines])

  const add = (line: Omit<Line, 'key'>) => {
    const key = `new-${++count.current}`
    setLines((all) => [...all, { ...line, key }])
    return key
  }

  function failed(e: unknown) {
    if (aborted(e)) return
    if (e instanceof api.OfflineError) return setMood('sleep')
    setMood('miss')
    setNotice(
      micError(e)
        ? '마이크를 쓸 수 없어. 설정에서 마이크 권한을 켜 줘.'
        : e instanceof api.ApiError
          ? e.message
          : '잘 안 됐어. 다시 해 줘.',
    )
  }

  function begin() {
    work.current?.stop.abort()
    player.stop()
    setNotice('')
    const mine = { stop: new AbortController(), finish: new AbortController() }
    work.current = mine
    return mine
  }

  function stop() {
    work.current?.stop.abort()
    player.stop()
    setMood('idle')
  }

  async function ask(text: string, spoken: boolean, mine = begin()) {
    setMood('think')
    let key = ''
    let asksBack = false
    try {
      for await (const event of api.chat(text, spoken, shown.current, mine.stop.signal)) {
        if (mine.stop.signal.aborted) return
        if (event.type === 'user') {
          add({ role: 'user', text: event.text, cards: [] })
          key = add({ role: 'assistant', text: '', cards: [] })
        } else if (event.type === 'delta') {
          setLines((all) => all.map((l) => (l.key === key ? { ...l, text: l.text + event.text } : l)))
        } else if (event.type === 'card' || event.type === 'memory') {
          if (event.card.kind === 'confirm') {
            asksBack = true
            shown.current = event.card.id ?? ''
          }
          setLines((all) => all.map((l) => (l.key === key ? { ...l, cards: [...l.cards, event.card] } : l)))
        } else if (event.type === 'audio') {
          player.add(event.wav, () => setMood('speak'))
        } else if (event.type === 'notice') {
          setNotice(event.text)
        } else {
          // 답은 다 왔다. 기억할 것을 고르는 일이 남아도 소리가 끝나면 대기로 돌아간다
          void player.done().then(() => {
            if (mine.stop.signal.aborted) return
            // 말로 되물었으면 단추를 다시 누르지 않아도 대답을 듣는다
            if (asksBack && spoken) void talk()
            else setMood('idle')
          })
        }
      }
    } catch (e) {
      failed(e)
    }
  }

  async function talk() {
    const mine = begin()
    setMood('listen')
    try {
      const sound = await record(mine.stop.signal, mine.finish.signal)
      if (mine.stop.signal.aborted) return
      if (!sound) return setMood('miss')
      setMood('think')
      const text = await api.listen(sound, mine.stop.signal)
      if (!text) return setMood('miss')
      await ask(text, true, mine)
    } catch (e) {
      failed(e)
    }
  }

  async function connect() {
    try {
      await api.ping()
      const old = await api.history()
      setLines((now) => (now.length ? now : old.map((m) => ({ ...m, key: `old-${m.id}` }))))
      setMood((m) => (m === 'sleep' ? 'idle' : m))
    } catch (e) {
      failed(e)
    }
  }

  async function confirm(card: api.Card) {
    const mine = begin()
    setMood('think')
    try {
      add(await api.confirm(card))
      // 그 사이 다른 일을 시작했으면 그 일의 상태를 건드리지 않는다
      if (work.current === mine && !mine.stop.signal.aborted) setMood('done')
    } catch (e) {
      if (work.current === mine) failed(e)
    }
  }

  // 위젯을 누르면 앱이 '#listen'으로 열리거나, 열려 있던 화면에 deokbae-listen을 보낸다
  const latest = useRef({ talk, connect })
  useEffect(() => {
    latest.current = { talk, connect }
  })
  useEffect(() => {
    const hear = () => void latest.current.talk()
    const back = () => {
      if (document.visibilityState === 'visible') void latest.current.connect()
      else work.current?.finish.abort()
    }
    void latest.current.connect()
    if (location.hash === '#listen') {
      // 새로 고쳤을 때 다시 듣지 않게 지운다
      window.history.replaceState(null, '', location.pathname)
      hear()
    }
    window.addEventListener('deokbae-listen', hear)
    document.addEventListener('visibilitychange', back)
    return () => {
      window.removeEventListener('deokbae-listen', hear)
      document.removeEventListener('visibilitychange', back)
    }
  }, [])

  const busy = mood === 'think' || mood === 'speak'
  const listening = mood === 'listen'
  return (
    <main className="mx-auto flex h-full max-w-2xl flex-col px-4 pb-3">
      <h1 className="sr-only">AI Deokbae</h1>
      <canvas ref={canvas} aria-hidden="true" className="mx-auto aspect-square w-[min(70vw,38dvh)] shrink-0" />
      <p role="status" className="min-h-8 shrink-0 text-center">
        {notice || LABEL[mood]}
      </p>
      <section aria-label="대화" tabIndex={0} className="min-h-0 flex-1 overflow-y-auto py-2">
        <ol className="flex flex-col gap-3">
          {lines.map((line, i) => (
            <li key={line.key} className={line.role === 'user' ? 'ml-10 self-end' : 'mr-4 self-start'}>
              <span className="sr-only">{line.role === 'user' ? '나: ' : '덕배: '}</span>
              {line.text && (
                <p
                  className={`whitespace-pre-wrap break-words ${line.role === 'user' ? 'border-2 border-line px-3 py-1 text-soft' : ''}`}
                >
                  {line.text}
                </p>
              )}
              {line.cards.map((card, n) => (
                <CardView
                  key={n}
                  card={card}
                  onConfirm={i === lines.length - 1 ? () => void confirm(card) : undefined}
                />
              ))}
            </li>
          ))}
        </ol>
        <div ref={bottom} />
      </section>
      <button
        type="button"
        className={`mt-2 min-h-16 shrink-0 border-2 text-2xl ${listening ? 'border-ink bg-ink text-inverse' : 'border-ink'}`}
        onClick={() => (listening ? work.current?.finish.abort() : busy ? stop() : void talk())}
      >
        {listening ? '다 말했어' : busy ? '멈추기' : '말하기'}
      </button>
      <form
        className="mt-2 flex shrink-0 gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          const text = draft.trim()
          if (!text) return
          setDraft('')
          void ask(text, false)
        }}
      >
        <label htmlFor="draft" className="sr-only">
          글로 말하기
        </label>
        <input
          id="draft"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          autoComplete="off"
          enterKeyHint="send"
          placeholder="글로 말하기"
          className="min-h-11 min-w-0 flex-1 border-2 border-line bg-ground px-3 placeholder:text-soft"
        />
        <button type="submit" className="min-h-11 border-2 border-line px-4">
          보내기
        </button>
      </form>
    </main>
  )
}
