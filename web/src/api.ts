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
  done: z.boolean().optional(),
})
export type Item = z.infer<typeof Item>
const Card = z.looseObject({
  kind: z.string(),
  title: z.string(),
  detail: text,
  text,
  url: text,
  action: text,
  args: z.record(z.string(), z.string()).optional(),
  id: text,
  removable: z.boolean().optional(),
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
  cards: z.array(Card),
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

export const history = async () => z.array(Message).parse(await (await call('/api/messages')).json())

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
export async function* chat(
  ask: string,
  spoken: boolean,
  card: string,
  signal: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const { body } = await call('/api/chat', post({ text: ask, spoken, card }, signal))
  if (!body) return
  const reader = body.pipeThrough(new TextDecoderStream()).getReader()
  let rest = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return
      const lines = (rest + value).split('\n')
      rest = lines.pop() ?? ''
      for (const line of lines) if (line) yield Event.parse(JSON.parse(line))
    }
  } catch (e) {
    if (e instanceof TypeError) throw new OfflineError()
    throw e
  } finally {
    // 멈추면 서버도 답 만들기를 그치게 연결을 닫는다
    await reader.cancel().catch(() => {})
  }
}
