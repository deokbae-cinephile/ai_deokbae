import { expect, test } from 'vitest'
import { Endpoint, toWav } from './recorder.ts'

const feed = (ears: Endpoint, rms: number, ms: number) => {
  let state: ReturnType<Endpoint['feed']> = 'listen'
  for (let t = 0; t < ms && state === 'listen'; t += 10) state = ears.feed(rms, 10)
  return state
}

test('말을 마치고 조용해지면 듣기를 끝낸다', () => {
  const ears = new Endpoint()
  expect(feed(ears, 0.002, 500)).toBe('listen')
  expect(feed(ears, 0.1, 1500)).toBe('listen')
  expect(feed(ears, 0.002, 800)).toBe('listen') // 말 사이의 짧은 쉼
  expect(feed(ears, 0.1, 500)).toBe('listen')
  expect(feed(ears, 0.002, 2000)).toBe('done')
})

test('시작하자마자 말해도 말로 알아듣는다', () => {
  const ears = new Endpoint()
  feed(ears, 0.1, 1000)
  expect(feed(ears, 0.002, 2000)).toBe('done')
})

test('말이 없거나 달칵 소리뿐이면 그만 듣는다', () => {
  const ears = new Endpoint()
  feed(ears, 0.002, 500)
  feed(ears, 0.2, 40)
  expect(feed(ears, 0.002, 8000)).toBe('empty')
})

test('16kHz 모노 WAV를 만든다', async () => {
  const bytes = new DataView(await toWav([new Float32Array([0, 1, -2])]).arrayBuffer())
  expect(bytes.byteLength).toBe(50)
  expect(bytes.getUint32(24, true)).toBe(16000)
  expect([44, 46, 48].map((at) => bytes.getInt16(at, true))).toEqual([0, 32767, -32767])
})
