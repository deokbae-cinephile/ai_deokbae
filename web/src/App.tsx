import { useEffect, useRef, useState } from 'react'
import * as api from './api.ts'
import { CardView } from './CardView.tsx'
import { drawFace, type Mood } from './face.ts'
import { Player } from './player.ts'
import { flush, keep } from './notes.ts'
import { shrink } from './photo.ts'
import { record } from './recorder.ts'
import { RecordsView } from './RecordsView.tsx'
import { SettingsView } from './SettingsView.tsx'
import { TodayView } from './TodayView.tsx'

const LABEL: Record<Mood, string> = {
  idle: '',
  listen: '듣고 있어',
  think: '생각 중이야',
  speak: '말하는 중',
  done: '다 했어',
  miss: '잘 못 들었어. 다시 말해 줘',
  sleep: '맥이랑 연결이 끊겼어',
}
const TABS = [
  ['chat', '대화'],
  ['today', '오늘'],
  ['records', '기록'],
  ['settings', '설정'],
] as const
type Tab = (typeof TABS)[number][0]
const HERE_MS = 10 * 60_000 // 위치는 10분에 한 번만 새로 본다
const REACTION_MS = 2000 // 완료·못 알아들음은 잠깐 보이고 대기로 돌아감

type Line = { key: string; id?: number; wrong?: boolean; role: 'user' | 'assistant'; text: string; cards: api.Card[] }

const aborted = (e: unknown) => e instanceof DOMException && e.name === 'AbortError'
const micError = (e: unknown) =>
  e instanceof DOMException && (e.name === 'NotAllowedError' || e.name === 'NotFoundError')

export function App() {
  const [mood, setMood] = useState<Mood>('idle')
  const [notice, setNotice] = useState('')
  const [lines, setLines] = useState<Line[]>([])
  const [draft, setDraft] = useState('')
  const [tab, setTab] = useState<Tab>('chat')
  const [photo, setPhoto] = useState('')
  const [wake, setWake] = useState(false)
  // 잠금 화면 위에서 열었으면 지난 대화와 다른 화면을 가린다
  const [locked, setLocked] = useState(() => window.location.hash === '#listen-locked')
  const spot = useRef<{ lat: number; lon: number } | null>(null)
  const looked = useRef(0)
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

  useEffect(() => {
    // 키보드가 열려 대화 칸이 줄어들면 최근 대화가 아래로 밀려나므로 다시 맞춘다
    const keep = () => {
      if (document.activeElement?.id === 'draft') bottom.current?.scrollIntoView({ block: 'end' })
    }
    window.addEventListener('resize', keep)
    return () => window.removeEventListener('resize', keep)
  }, [])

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
    setTab('chat')
    const image = photo
    setPhoto('')
    let open = ''
    let key = ''
    let asksBack = false
    try {
      for await (const event of api.chat(
        { text, spoken, card: shown.current, image, ...spot.current },
        mine.stop.signal,
      )) {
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
          open = event.card.open ?? open
          setLines((all) => all.map((l) => (l.key === key ? { ...l, cards: [...l.cards, event.card] } : l)))
        } else if (event.type === 'audio') {
          player.add(event.wav, () => setMood('speak'))
        } else if (event.type === 'notice') {
          setNotice(event.text)
        } else {
          setLines((all) => all.map((l) => (l.key === key ? { ...l, id: event.id } : l)))
          // 답은 다 왔다. 기억할 것을 고르는 일이 남아도 소리가 끝나면 대기로 돌아간다
          void player.done().then(() => {
            if (mine.stop.signal.aborted) return
            // 말로 되물었으면 단추를 다시 누르지 않아도 대답을 듣는다
            if (asksBack && spoken) return void talk()
            setMood('idle')
            // 길 안내나 근처 찾기는 말을 마친 뒤 지도를 연다
            if (open) window.location.href = open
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
      void flush().catch((e: unknown) => setNotice(e instanceof api.ApiError ? e.message : ''))
      void api.settings().then(
        (s) => setWake(s.wake),
        () => {},
      )
      locate()
      const old = await api.history()
      setLines((now) => (now.length ? now : old.map((m) => ({ ...m, key: `old-${m.id}` }))))
      setMood((m) => (m === 'sleep' ? 'idle' : m))
    } catch (e) {
      failed(e)
    }
  }

  /** 앱을 쓸 때의 위치를 맥에 알려 그곳의 날씨와 거리를 본다. 허락하지 않으면 기본 지역을 쓴다 */
  function locate() {
    if (Date.now() - looked.current < HERE_MS || !navigator.geolocation) return
    looked.current = Date.now()
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        spot.current = { lat: coords.latitude, lon: coords.longitude }
        void api.here(coords.latitude, coords.longitude).catch(() => {})
      },
      () => {},
      { maximumAge: HERE_MS, timeout: 15_000 },
    )
  }

  /** 브리핑을 화면에 보이고 소리로 읽는다 */
  async function brief(name: string) {
    const mine = begin()
    setTab('chat')
    setMood('think')
    try {
      const made = await api.briefing(name)
      if (mine.stop.signal.aborted) return
      add({ role: 'assistant', text: made.text, cards: made.cards })
      for await (const event of api.read(made.text, mine.stop.signal))
        if (event.type === 'audio') player.add(event.wav, () => setMood('speak'))
      await player.done()
      if (!mine.stop.signal.aborted) setMood('idle')
    } catch (e) {
      failed(e)
    }
  }

  /** 앱이나 위젯, 알림이 시킨 일 */
  function work_(what: string) {
    if (what === 'unlocked') return setLocked(false)
    if (what === 'listen' || what === 'listen-locked') {
      if (what === 'listen-locked') {
        setLocked(true)
        setLines([])
      }
      setTab('chat')
      void talk()
    } else if (what.startsWith('read-')) void brief(what.slice(5))
    else if (what === 'today') setTab('today')
  }

  async function memo(text: string, images: string[] = [], url = '') {
    try {
      setNotice(
        (await keep({ kind: 'memo', text, url, images }))
          ? '메모로 저장했어'
          : '휴대폰에 적어 뒀어. 맥이랑 이어지면 저장할게',
      )
      return true
    } catch (e) {
      setNotice(e instanceof api.ApiError ? e.message : '저장하지 못했어')
      return false
    }
  }

  /** 다른 앱에서 공유받은 것 */
  function shared(given: { text?: string; image?: string }) {
    const text = given.text ?? ''
    const url = /https?:\/\/\S+/.exec(text)?.[0] ?? ''
    void memo(text.replace(url, '').trim(), given.image ? [given.image] : [], url)
  }

  async function mark(line: Line) {
    if (!line.id) return
    try {
      await api.wrong(line.id)
      setLines((all) => all.map((l) => (l.key === line.key ? { ...l, wrong: true } : l)))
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

  // 위젯을 누르면 앱이 '#listen'처럼 할 일을 붙여 열리거나, 열려 있던 화면에 deokbae-do를 보낸다
  const latest = useRef({ work_, connect, shared })
  useEffect(() => {
    latest.current = { work_, connect, shared }
  })
  useEffect(() => {
    const detail = (e: Event): unknown => (e instanceof CustomEvent ? e.detail : null)
    const told = (e: Event) => latest.current.work_(String(detail(e)))
    const got = (e: Event) => {
      const given = detail(e)
      if (given && typeof given === 'object') latest.current.shared(given)
    }
    const missing = () => setNotice('그 앱이 없어. 다른 지도를 눌러 줘')
    const back = () => {
      if (document.visibilityState === 'visible') void latest.current.connect()
      else work.current?.finish.abort()
    }
    void latest.current.connect()
    const what = location.hash.slice(1)
    if (what) {
      // 새로 고쳤을 때 다시 듣지 않게 지운다
      window.history.replaceState(null, '', location.pathname)
      latest.current.work_(what)
    }
    window.addEventListener('deokbae-do', told)
    window.addEventListener('deokbae-share', got)
    window.addEventListener('deokbae-noapp', missing)
    document.addEventListener('visibilitychange', back)
    return () => {
      window.removeEventListener('deokbae-do', told)
      window.removeEventListener('deokbae-share', got)
      window.removeEventListener('deokbae-noapp', missing)
      document.removeEventListener('visibilitychange', back)
    }
  }, [])

  // 쉬는 동안에만 부르는 말을 기다린다. 덕배가 말하는 소리를 스스로 듣지 않게 한다
  const waiting = wake && mood === 'idle'
  useEffect(() => {
    if (!waiting) return
    const stop = new AbortController()
    const never = new AbortController().signal
    void (async () => {
      while (!stop.signal.aborted) {
        if (document.visibilityState !== 'visible') {
          await new Promise((next) => setTimeout(next, 1000))
          continue
        }
        const sound = await record(stop.signal, never)
        if (!sound) continue
        const { called, text } = await api.wake(sound, stop.signal)
        if (called) return latestAsk.current(text)
      }
    })().catch((e: unknown) => {
      // 마이크를 쓸 수 없거나 연결이 끊기면 그만 기다린다
      if (!aborted(e)) setWake(false)
    })
    return () => stop.abort()
  }, [waiting])
  const latestAsk = useRef<(text: string) => void>(() => {})
  useEffect(() => {
    latestAsk.current = (text) => void (text ? ask(text, true) : talk())
  })

  const busy = mood === 'think' || mood === 'speak'
  const listening = mood === 'listen'
  const offline = mood === 'sleep'
  const seen = locked ? lines.filter((l) => l.key.startsWith('new-')) : lines
  return (
    <div className="mx-auto flex h-full max-w-2xl flex-col">
      <h1 className="sr-only">AI Deokbae</h1>
      <main className="flex min-h-0 flex-1 flex-col px-4">
        {/* 얼굴은 다른 탭에서도 지우지 않고 가려만 둔다 (다시 만들면 느리다) */}
        <div className={tab === 'chat' ? 'flex min-h-0 flex-1 flex-col' : 'hidden'}>
          {/* 키보드가 열리면 얼굴을 줄여 대화가 보일 자리를 남긴다 */}
          <canvas
            ref={canvas}
            aria-hidden="true"
            className="mx-auto mt-6 aspect-square w-[min(64vw,34dvh)] shrink-0 [@media(max-height:500px)]:mt-1 [@media(max-height:500px)]:w-[18dvh]"
          />
          <p role="status" className="min-h-8 shrink-0 text-center">
            {notice || LABEL[mood] || (waiting ? '"덕배형"이라고 불러 줘' : '')}
          </p>
          <section aria-label="대화" tabIndex={0} className="fade-edges min-h-0 flex-1 overflow-y-auto">
            <ol className="flex flex-col gap-3">
              {seen.map((line, i) => (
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
                      onConfirm={i === seen.length - 1 ? () => void confirm(card) : undefined}
                    />
                  ))}
                  {line.role === 'assistant' && line.id && (
                    <button
                      type="button"
                      disabled={line.wrong}
                      onClick={() => void mark(line)}
                      className="min-h-8 pr-3 text-sm text-soft underline disabled:no-underline"
                    >
                      {line.wrong ? '틀렸다고 적어 뒀어' : '틀렸어'}
                    </button>
                  )}
                </li>
              ))}
            </ol>
            <div ref={bottom} />
          </section>
          {photo && (
            <p className="flex items-center gap-3 py-2">
              <img src={photo} alt="보낼 사진" className="h-16 border-2 border-line" />
              <button type="button" onClick={() => setPhoto('')} className="min-h-11 px-2 underline">
                사진 빼기
              </button>
            </p>
          )}
          <button
            type="button"
            className={`mt-2 min-h-16 shrink-0 border-2 text-2xl ${listening ? 'border-ink bg-ink text-inverse' : 'border-ink'}`}
            onClick={() =>
              offline ? void connect() : listening ? work.current?.finish.abort() : busy ? stop() : void talk()
            }
          >
            {offline ? '다시 연결하기' : listening ? '다 말했어' : busy ? '멈추기' : '말하기'}
          </button>
          <form
            className="my-2 flex shrink-0 gap-2"
            onSubmit={async (e) => {
              e.preventDefault()
              const text = draft.trim()
              if (!text && !photo) return
              if (offline) {
                if (await memo(text, photo ? [photo] : [])) {
                  setDraft('')
                  setPhoto('')
                }
                return
              }
              setDraft('')
              void ask(text || '이 사진 봐 줘', false)
            }}
          >
            <label className="grid min-h-11 min-w-11 cursor-pointer place-items-center border-2 border-line px-2 focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ink">
              사진
              <input
                type="file"
                accept="image/*"
                className="sr-only"
                onChange={async (e) => {
                  const file = e.target.files?.[0]
                  e.target.value = ''
                  if (file) setPhoto(await shrink(file).catch(() => (setNotice('사진을 읽지 못했어'), '')))
                }}
              />
            </label>
            <label htmlFor="draft" className="sr-only">
              {offline ? '메모' : '글로 말하기'}
            </label>
            <input
              id="draft"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              autoComplete="off"
              enterKeyHint="send"
              placeholder={offline ? '메모해 두기' : '글로 말하기'}
              className="min-h-11 min-w-0 flex-1 border-2 border-line bg-ground px-3 placeholder:text-soft"
            />
            <button type="submit" className="min-h-11 border-2 border-line px-4">
              {offline ? '적기' : '보내기'}
            </button>
          </form>
        </div>
        {tab !== 'chat' && (
          <section
            aria-label={TABS.find(([name]) => name === tab)?.[1]}
            tabIndex={0}
            className="fade-edges min-h-0 flex-1 overflow-y-auto"
          >
            {tab === 'today' ? (
              <TodayView />
            ) : tab === 'records' ? (
              <RecordsView />
            ) : (
              <SettingsView onChange={(s) => setWake(s.wake)} />
            )}
          </section>
        )}
      </main>
      <nav aria-label="화면" hidden={locked} className={locked ? '' : 'flex shrink-0 border-t-2 border-line'}>
        {TABS.map(([name, label]) => (
          <button
            key={name}
            type="button"
            aria-current={tab === name ? 'page' : undefined}
            onClick={() => setTab(name)}
            className={`min-h-12 flex-1 ${tab === name ? 'bg-ink text-inverse' : 'text-soft'}`}
          >
            {label}
          </button>
        ))}
      </nav>
    </div>
  )
}
