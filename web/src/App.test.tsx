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
let answers: Record<string, () => Response | Promise<Response>>

beforeEach(() => {
  heard.mockReset().mockResolvedValue(new Blob(['x']))
  answers = {
    '/api/status': () => json({}),
    '/api/messages': () => json([]),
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

test('위젯을 누르면 단추를 누르지 않아도 바로 듣는다', async () => {
  heard.mockReturnValue(new Promise(() => {}))
  window.location.hash = '#listen'
  render(<App />)
  expect(await screen.findByText('듣고 있어')).toBeVisible()
  expect(window.location.hash).toBe('')
  // 이미 열려 있던 앱
  window.dispatchEvent(new Event('deokbae-listen'))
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
