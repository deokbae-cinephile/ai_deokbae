import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { axe } from 'vitest-axe'
import { App } from './App.tsx'
import { record } from './recorder.ts'

vi.mock('./recorder.ts', () => ({ record: vi.fn() }))

const heard = vi.mocked(record)
const json = (body: unknown) => new Response(JSON.stringify(body))
const flow = (...events: object[]) => new Response(events.map((e) => JSON.stringify(e) + '\n').join(''))
const SETTINGS = {
  tone: '',
  my_name: '',
  mute: false,
  briefing: '08:00',
  evening: '21:00',
  private_push: false,
  place: '가상구',
  wake: false,
  leave: true,
  locked: true,
  navi: '네이버 지도',
  model: '',
}
let answers: Record<string, () => Response | Promise<Response>>

beforeEach(() => {
  localStorage.clear()
  heard.mockReset().mockResolvedValue(new Blob(['x']))
  answers = {
    '/api/status': () => json({}),
    '/api/messages': () => json([]),
    '/api/settings': () => json(SETTINGS),
    '/api/share': () => json({ ok: true }),
    '/api/listen': () => json({ text: '내일 일정 뭐 있어?' }),
    '/api/chat': () =>
      flow(
        { type: 'user', id: 1, text: '내일 일정 뭐 있어?' },
        { type: 'delta', text: '내일 오후 3시에 ' },
        { type: 'delta', text: '치과 있어.' },
        { type: 'done', id: 2 },
      ),
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (path: string) => answers[path]()),
  )
})

test('단추를 누르면 듣고 답을 글로 보인다', async () => {
  const { container } = render(<App />)
  await userEvent.click(screen.getByRole('button', { name: '말하기' }))
  expect(await screen.findByText('내일 오후 3시에 치과 있어.')).toBeVisible()
  expect(screen.getByText('내일 일정 뭐 있어?')).toBeVisible()
  expect(await screen.findByRole('button', { name: '말하기' })).toBeVisible()
  expect((await axe(container)).violations).toEqual([])
})

test('글을 쓰려고 키보드가 열리면 최근 대화로 맞춘다', async () => {
  render(<App />)
  const moved = vi.spyOn(Element.prototype, 'scrollIntoView')
  window.dispatchEvent(new Event('resize'))
  expect(moved).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('textbox'))
  moved.mockClear()
  window.dispatchEvent(new Event('resize'))
  expect(moved).toHaveBeenCalledOnce()
  moved.mockRestore()
})

test('위젯을 누르면 단추를 누르지 않아도 바로 듣는다', async () => {
  heard.mockReturnValue(new Promise(() => {}))
  window.location.hash = '#listen'
  render(<App />)
  expect(await screen.findByText('듣고 있어')).toBeVisible()
  expect(window.location.hash).toBe('')
  // 이미 열려 있던 앱
  window.dispatchEvent(new CustomEvent('deokbae-do', { detail: 'listen' }))
  await waitFor(() => expect(heard).toHaveBeenCalledTimes(2))
})

test('말로 되물으면 이어서 대답을 듣고, 단추로도 확인할 수 있다', async () => {
  const card = {
    kind: 'confirm',
    title: '일정 등록',
    detail: '내일 오후 3시 치과',
    action: 'event',
    args: { name: '치과' },
  }
  answers['/api/chat'] = () =>
    flow(
      { type: 'user', id: 1, text: '치과 등록해 줘' },
      { type: 'card', card },
      { type: 'delta', text: "맞으면 '응'이라고 해 줘." },
      { type: 'done', id: 2 },
    )
  answers['/api/confirm'] = () => json({ id: 3, text: '치과, 저장했어.', cards: [] })
  heard.mockResolvedValueOnce(new Blob(['x'])).mockReturnValue(new Promise(() => {}))
  render(<App />)
  await userEvent.click(screen.getByRole('button', { name: '말하기' }))
  await waitFor(() => expect(heard).toHaveBeenCalledTimes(2))
  await userEvent.click(screen.getByRole('button', { name: '응, 맞아' }))
  expect(await screen.findByText('치과, 저장했어.')).toBeVisible()
})

test('맥이 꺼져 있으면 연결이 끊겼다고 알린다', async () => {
  answers['/api/status'] = () => new Response('', { status: 502 })
  render(<App />)
  expect(await screen.findByText('맥이랑 연결이 끊겼어')).toBeVisible()
})

test('마이크를 쓸 수 없으면 까닭을 알린다', async () => {
  heard.mockRejectedValue(new DOMException('', 'NotAllowedError'))
  render(<App />)
  await userEvent.click(screen.getByRole('button', { name: '말하기' }))
  expect(await screen.findByText(/마이크 권한을 켜 줘/)).toBeVisible()
})

test('글로도 말할 수 있다', async () => {
  render(<App />)
  await userEvent.type(screen.getByLabelText('글로 말하기'), '내일 일정{Enter}')
  expect(await screen.findByText('내일 오후 3시에 치과 있어.')).toBeVisible()
  expect(heard).not.toHaveBeenCalled()
})

test('여러 개 가운데 고르라고 하면 눌러서 끝낼 수 있다', async () => {
  const items = [
    { text: '우유 사기', line: '- [ ] 우유 사기' },
    { text: '우유 배달 끊기', line: '- [ ] 우유 배달 끊기' },
  ]
  answers['/api/messages'] = () =>
    json([{ id: 1, role: 'assistant', text: '골라 줘.', cards: [{ kind: 'todos', title: '끝낸 일 고르기', items }] }])
  answers['/api/todos/mark'] = () => json({ ok: true })
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: '우유 사기 끝냄' }))
  expect(await screen.findByText('했어')).toBeVisible()
  const [, init] = vi.mocked(fetch).mock.calls.find(([path]) => path === '/api/todos/mark') ?? []
  expect(init?.body).toBe(JSON.stringify({ line: '- [ ] 우유 사기', done: true }))
})

test('모르는 모양의 카드가 있어도 대화는 보인다', async () => {
  const items = [{ id: 1, text: '빨래', when: '오늘 오후 2시', done: 0 }]
  answers['/api/messages'] = () =>
    json([
      { id: 1, role: 'assistant', text: '알려 줄게.', cards: [{ kind: 'reminders', title: '알림 예약', items }] },
      { id: 2, role: 'assistant', text: '이것도 보여.', cards: [{ kind: 1 }] },
    ])
  render(<App />)
  expect(await screen.findByText('오늘 오후 2시 빨래')).toBeVisible()
  expect(screen.getByText('이것도 보여.')).toBeVisible()
})

test('기록 카드에 날짜와 값을 적는다', async () => {
  const items = [{ date: '2027-01-01', name: '걷기', value: '30분' }]
  answers['/api/messages'] = () =>
    json([{ id: 1, role: 'assistant', text: '봐.', cards: [{ kind: 'health', title: '건강', items }] }])
  render(<App />)
  expect(await screen.findByText('2027-01-01 걷기 30분')).toBeVisible()
})

const sent = (path: string) =>
  vi
    .mocked(fetch)
    .mock.calls.filter(([to]) => to === path)
    .filter(([, init]) => init?.body)
    .map(([, init]) => JSON.parse(String(init?.body)))

test('연결이 끊긴 동안 적은 메모는 이어지면 한 번만 보낸다', async () => {
  answers['/api/status'] = () => new Response('', { status: 502 })
  answers['/api/share'] = () => new Response('', { status: 502 })
  render(<App />)
  await userEvent.type(await screen.findByLabelText('메모'), '미끼 사기{Enter}')
  expect(await screen.findByText(/휴대폰에 적어 뒀어/)).toBeVisible()
  answers['/api/status'] = () => json({})
  answers['/api/share'] = () => json({ ok: true })
  await userEvent.click(screen.getByRole('button', { name: '다시 연결하기' }))
  await waitFor(() => expect(localStorage.getItem('deokbae-notes')).toBe('[]'))
  const notes = sent('/api/share')
  expect(new Set(notes.map((n) => n.id)).size).toBe(1)
  expect(notes.at(-1)).toMatchObject({ kind: 'memo', text: '미끼 사기' })
})

test('다른 앱에서 공유한 링크를 메모로 저장한다', async () => {
  render(<App />)
  window.dispatchEvent(new CustomEvent('deokbae-share', { detail: { text: '좋은 글 https://example.com/a' } }))
  expect(await screen.findByText('메모로 저장했어')).toBeVisible()
  expect(sent('/api/share')[0]).toMatchObject({ text: '좋은 글', url: 'https://example.com/a' })
})

test('알림을 누르면 브리핑을 보이고 읽는다', async () => {
  answers['/api/briefing/briefing'] = () => json({ title: '아침 브리핑', text: '오늘 일정은 없어.', cards: [] })
  answers['/api/read'] = () => flow()
  window.location.hash = '#read-briefing'
  render(<App />)
  expect(await screen.findByText('오늘 일정은 없어.')).toBeVisible()
  await waitFor(() => expect(sent('/api/read')).toEqual([{ text: '오늘 일정은 없어.' }]))
})

test('부르는 말을 기다리다가 부르면 답한다', async () => {
  answers['/api/settings'] = () => json({ ...SETTINGS, wake: true })
  const replies = [
    { called: false, text: '' },
    { called: true, text: '내일 일정 뭐 있어?' },
  ]
  answers['/api/listen?wake=true'] = () => json(replies.shift())
  heard
    .mockResolvedValueOnce(new Blob(['x']))
    .mockResolvedValueOnce(new Blob(['x']))
    .mockReturnValue(new Promise(() => {}))
  render(<App />)
  expect(await screen.findByText('내일 오후 3시에 치과 있어.')).toBeVisible()
  expect(sent('/api/chat')[0]).toMatchObject({ text: '내일 일정 뭐 있어?', spoken: true })
})

const today = {
  events: [
    { name: '어머니 생신', when: '모레', lunar: true, yearly: true, line: '| 어머니 생신 |' },
    { name: '분리수거', when: '오늘', repeat: '매주', line: '| 분리수거 |' },
    { name: '분리수거', when: '1월 8일 금요일', repeat: '매주', line: '| 분리수거 |' },
  ],
  todos: [{ text: '우유 사기', done: false, due: '2027-01-02', line: '- [ ] 우유 사기' }],
  reminders: [{ id: 3, text: '약', when: '오늘 오후 9시', repeat: '매일' }],
  trips: [],
  weather: null,
  bad_lines: [],
}

test('오늘 화면에서 일정을 넣고 할 일을 끝낸다', async () => {
  answers['/api/today'] = () => json(today)
  answers['/api/todos/mark'] = () => json({ ok: true })
  answers['/api/schedule'] = () => json({ name: '치과' })
  const { container } = render(<App />)
  await userEvent.click(screen.getByRole('button', { name: '오늘' }))
  expect(await screen.findByText('모레 어머니 생신 (음력)')).toBeVisible()
  expect(screen.getAllByText(/분리수거/)).toHaveLength(1)
  expect((await axe(container)).violations).toEqual([])
  await userEvent.click(screen.getByRole('checkbox', { name: '우유 사기 (1월 2일까지)' }))
  await waitFor(() => expect(sent('/api/todos/mark')).toEqual([{ line: '- [ ] 우유 사기', done: true }]))
  await userEvent.click(screen.getByText('일정 넣기'))
  await userEvent.type(screen.getByLabelText('이름'), '치과')
  await userEvent.type(screen.getByLabelText('날짜'), '2027-01-05')
  await userEvent.click(screen.getByLabelText('해마다(음력)'))
  await userEvent.click(screen.getAllByRole('button', { name: '넣기' })[0])
  await waitFor(() =>
    expect(sent('/api/schedule')).toEqual([
      { action: 'anniversary', args: { name: '치과', month_day: '01-05', calendar: '음력' } },
    ]),
  )
})

test('기록 화면에서 기억을 지운다', async () => {
  answers['/api/records'] = () =>
    json({
      memory: [{ text: '커피를 마시지 않음', name: '취향', line: '- 커피' }],
      money: {
        kind: 'money',
        title: '1월 가계부',
        total: 9000,
        groups: [{ name: '식비', amount: 9000 }],
        items: [{ date: '2027-01-01', name: '점심', amount: 9000, line: '| x |' }],
      },
      health: { kind: 'health', title: '최근 건강 기록', items: [] },
    })
  answers['/api/remove/memory'] = () => json({ ok: true })
  const { container } = render(<App />)
  await userEvent.click(screen.getByRole('button', { name: '기록' }))
  expect(await screen.findByText('01-01 점심 9,000원')).toBeVisible()
  expect((await axe(container)).violations).toEqual([])
  await userEvent.click(screen.getByRole('button', { name: '커피를 마시지 않음 (취향) 지우기' }))
  await waitFor(() => expect(sent('/api/remove/memory')).toEqual([{ line: '- 커피' }]))
})

test('설정을 바꾸면 바로 저장하고, 안 되면 까닭을 알린다', async () => {
  answers['/api/models'] = () => json({ models: ['작은-모델'], now: '큰-모델' })
  const { container } = render(<App />)
  await userEvent.click(screen.getByRole('button', { name: '설정' }))
  await userEvent.selectOptions(await screen.findByLabelText('길 안내 앱'), '티맵')
  expect(await screen.findByText('저장했어')).toBeVisible()
  expect(sent('/api/settings').at(-1)).toEqual({ navi: '티맵' })
  expect((await axe(container)).violations).toEqual([])
  answers['/api/settings'] = () =>
    new Response(JSON.stringify({ detail: 'LM Studio에 없는 모델이야.' }), { status: 422 })
  await userEvent.selectOptions(screen.getByLabelText('답하는 모델'), '작은-모델')
  expect(await screen.findByRole('alert')).toHaveTextContent('LM Studio에 없는 모델이야.')
})

test('틀린 답을 표시하고, 방금 한 기억을 잊게 한다', async () => {
  answers['/api/chat'] = () =>
    flow(
      { type: 'user', id: 1, text: '커피 안 마셔' },
      { type: 'delta', text: '그렇구나.' },
      { type: 'done', id: 2 },
      { type: 'memory', card: { kind: 'memory', title: '기억했어', text: '커피를 마시지 않음', line: '- 커피' } },
    )
  answers['/api/feedback'] = () => json({ ok: true })
  answers['/api/remove/memory'] = () => json({ ok: true })
  render(<App />)
  await userEvent.type(screen.getByLabelText('글로 말하기'), '커피 안 마셔{Enter}')
  await userEvent.click(await screen.findByRole('button', { name: '틀렸어' }))
  expect(await screen.findByText('틀렸다고 적어 뒀어')).toBeVisible()
  expect(sent('/api/feedback')).toEqual([{ message_id: 2, kind: '답' }])
  await userEvent.click(screen.getByRole('button', { name: '잊어 줘' }))
  expect(await screen.findByText('잊었어')).toBeVisible()
})

test('지난 대화를 찾아 지운다', async () => {
  const empty = { kind: 'x', title: '기록', items: [] }
  answers['/api/records'] = () => json({ memory: [], money: empty, health: empty })
  answers['/api/messages?q=' + encodeURIComponent('치과')] = () =>
    json([{ id: 7, role: 'user', text: '치과 언제야', cards: [], created: '2027-01-01T10:00:00' }])
  answers['/api/messages/7'] = () => json({ ok: true })
  render(<App />)
  await userEvent.click(screen.getByRole('button', { name: '기록' }))
  await userEvent.type(await screen.findByLabelText('찾을 말'), '치과{Enter}')
  await userEvent.click(await screen.findByRole('button', { name: '01-01 나: 치과 언제야 지우기' }))
  expect(await screen.findByText('0개 찾았어')).toBeVisible()
})

test('잠금 화면에서 열면 지난 대화와 다른 화면을 가리고, 풀면 보인다', async () => {
  heard.mockReturnValue(new Promise(() => {}))
  answers['/api/messages'] = () => json([{ id: 1, role: 'assistant', text: '어제 한 이야기', cards: [] }])
  window.location.hash = '#listen-locked'
  render(<App />)
  expect(await screen.findByText('듣고 있어')).toBeVisible()
  expect(screen.queryByText('어제 한 이야기')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: '기록' })).not.toBeInTheDocument()
  window.dispatchEvent(new CustomEvent('deokbae-do', { detail: 'unlocked' }))
  expect(await screen.findByText('어제 한 이야기')).toBeVisible()
  expect(screen.getByRole('button', { name: '기록' })).toBeVisible()
})
