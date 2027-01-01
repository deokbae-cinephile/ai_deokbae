import { z } from 'zod'

// 서버의 보안 규칙(CSP)이 막는 코드 생성을 쓰지 않게 한다
z.config({ jitless: true })

/** 화면에 그대로 보여도 되는 오류 */
export class ApiError extends Error {}
/** 맥이 꺼졌거나 연결이 끊김 */
export class OfflineError extends ApiError {
  constructor() {
    super('맥이랑 연결이 끊겼어')
  }
}

const text = z.string().nullish()
const Item = z.looseObject({
  text,
  name: text,
  title: text,
  when: text,
  time: text,
  due: text,
  url: text,
  line: text,
  date: text,
  value: text,
  memo: text,
  amount: z.number().nullish(),
  place: text,
  // 할 일은 참·거짓, 알림은 0·1로 온다
  done: z.union([z.boolean(), z.number()]).transform(Boolean).optional(),
  far: text,
  address: text,
  left: text,
  lunar: z.boolean().optional(),
  repeat: text,
  yearly: z.boolean().optional(),
  id: z.number().nullish(),
})
export type Item = z.infer<typeof Item>
const Card = z.looseObject({
  kind: z.string(),
  title: z.string(),
  detail: text,
  text,
  url: text,
  action: text,
  open: text,
  links: z.array(z.object({ name: z.string(), url: z.string() })).optional(),
  args: z.record(z.string(), z.string()).optional(),
  id: text,
  line: text,
  removable: z.boolean().optional(),
  postpone: text,
  total: z.number().nullish(),
  groups: z.array(z.object({ name: z.string(), amount: z.number() })).optional(),
  items: z.array(Item).optional(),
  sky: text,
  low: z.number().nullish(),
  high: z.number().nullish(),
  rain: z.number().nullish(),
})
export type Card = z.infer<typeof Card>

const Message = z.object({
  id: z.number(),
  role: z.enum(['user', 'assistant']),
  text: z.string(),
  created: z.string().optional(),
  wrong: z.boolean().optional(),
  // 읽지 못하는 카드가 있어도 대화는 보인다
  cards: z.array(Card).catch([]),
})
export type Message = z.infer<typeof Message>

const Event = z.discriminatedUnion('type', [
  z.object({ type: z.literal('user'), id: z.number(), text: z.string() }),
  z.object({ type: z.literal('delta'), text: z.string() }),
  z.object({ type: z.literal('card'), card: Card }),
  z.object({ type: z.literal('memory'), card: Card }),
  z.object({ type: z.literal('audio'), text: z.string(), wav: z.string() }),
  z.object({ type: z.literal('notice'), text: z.string() }),
  z.object({ type: z.literal('done'), id: z.number() }),
])
export type ChatEvent = z.infer<typeof Event>

async function call(path: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e
    throw new OfflineError()
  }
  // 맥이 꺼져 있으면 중간의 Tailscale이 502로 답한다
  if (response.status === 502 || response.status === 504) throw new OfflineError()
  if (!response.ok) {
    const told = z.object({ detail: z.string() }).safeParse(await response.json().catch(() => null))
    throw new ApiError(told.success ? told.data.detail : '잘 안 됐어. 다시 해 줘.')
  }
  return response
}

const post = (body: unknown, signal?: AbortSignal): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
  signal,
})

export const ping = async () => void (await call('/api/status'))

export const history = async (find = '') =>
  z.array(Message).parse(await (await call(`/api/messages${find && `?q=${encodeURIComponent(find)}`}`)).json())
export const forget = async (id: number) => void (await call(`/api/messages/${id}`, { method: 'DELETE' }))
/** 틀린 답을 모아 두었다가 고친 뒤 다시 시험한다 */
export const wrong = async (id: number) => void (await call('/api/feedback', post({ message_id: id, kind: '답' })))

/** 부른 것이 아니면 called가 false이고 들은 말은 돌아오지 않는다 */
export async function wake(wav: Blob, signal: AbortSignal) {
  const response = await call('/api/listen?wake=true', { method: 'POST', body: wav, signal })
  return z.object({ called: z.boolean(), text: z.string() }).parse(await response.json())
}

const Today = z.object({
  events: z.array(Item),
  todos: z.array(Item),
  reminders: z.array(Item),
  trips: z.array(Item),
  weather: Card.nullable(),
  bad_lines: z.array(z.number()),
})
export type Today = z.infer<typeof Today>
export const today = async () => Today.parse(await (await call('/api/today')).json())

const Records = z.object({ memory: z.array(Item), money: Card, health: Card })
export type Records = z.infer<typeof Records>
export const records = async () => Records.parse(await (await call('/api/records')).json())

const Settings = z.object({
  tone: z.string(),
  my_name: z.string(),
  mute: z.boolean(),
  briefing: z.string(),
  evening: z.string(),
  private_push: z.boolean(),
  place: z.string(),
  wake: z.boolean(),
  leave: z.boolean(),
  locked: z.boolean(),
  navi: z.string(),
  model: z.string(),
})
export type Settings = z.infer<typeof Settings>
export const settings = async () => Settings.parse(await (await call('/api/settings')).json())
export const save = async (values: Partial<Settings>) =>
  Settings.parse(await (await call('/api/settings', { ...post(values), method: 'PUT' })).json())
export const models = async () =>
  z.object({ models: z.array(z.string()), now: z.string() }).parse(await (await call('/api/models')).json())

export const briefing = async (name: string) =>
  z
    .object({ title: z.string(), text: z.string(), cards: z.array(Card) })
    .parse(await (await call(`/api/briefing/${encodeURIComponent(name)}`)).json())

export const addTodo = async (words: string, due: string) => void (await call('/api/todos', post({ text: words, due })))
export const postpone = async (line: string, to: string) =>
  void (await call('/api/todos/mark', post({ line, postpone: to })))
export const addEvent = async (action: 'event' | 'anniversary', args: Record<string, string>) =>
  void (await call('/api/schedule', post({ action, args })))
export const dropReminder = async (id: number) => void (await call(`/api/reminders/${id}/remove`, { method: 'POST' }))
export const here = async (lat: number, lon: number) => void (await call('/api/here', post({ lat, lon })))

export type Note = { id: string; kind: 'memo' | 'todo'; text: string; url: string; images: string[] }
export const share = async (note: Note) => void (await call('/api/share', post(note)))

/** 녹음을 글로 바꾼다. 들린 말이 없으면 빈 글 */
export async function listen(wav: Blob, signal: AbortSignal): Promise<string> {
  const response = await call('/api/listen', { method: 'POST', body: wav, signal })
  return z.object({ text: z.string() }).parse(await response.json()).text
}

export async function confirm(card: Card): Promise<Message> {
  const response = await call('/api/confirm', post({ action: card.action, args: card.args, id: card.id ?? '' }))
  const said = z.object({ id: z.number(), text: z.string(), cards: z.array(Card) }).parse(await response.json())
  return { ...said, role: 'assistant' }
}

/** 목록에서 고른 것을 지우거나 끝낸다 */
export const remove = async (kind: string, line: string) => void (await call(`/api/remove/${kind}`, post({ line })))
export const finish = async (line: string, done = true) => void (await call('/api/todos/mark', post({ line, done })))

/** 답이 한 줄씩 오는 대로 내놓는다 */
type Ask = { text: string; spoken: boolean; card: string; image?: string; lat?: number; lon?: number }

export const chat = (ask: Ask, signal: AbortSignal) => events('/api/chat', ask, signal)
/** 글을 덕배 목소리로 읽는다 */
export const read = (words: string, signal: AbortSignal) => events('/api/read', { text: words }, signal)

async function* events(path: string, ask: unknown, signal: AbortSignal): AsyncGenerator<ChatEvent> {
  const { body } = await call(path, post(ask, signal))
  if (!body) return
  const reader = body.pipeThrough(new TextDecoderStream()).getReader()
  let rest = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return
      const lines = (rest + value).split('\n')
      rest = lines.pop() ?? ''
      for (const line of lines) {
        const event = Event.safeParse(line ? JSON.parse(line) : null)
        if (event.success) yield event.data
      }
    }
  } catch (e) {
    if (e instanceof TypeError) throw new OfflineError()
    throw e
  } finally {
    // 멈추면 서버도 답 만들기를 그치게 연결을 닫는다
    await reader.cancel().catch(() => {})
  }
}
