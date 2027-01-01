const RATE = 16000
const QUIET_MS = 1300 // 말을 마친 것으로 보는 침묵
const WAIT_MS = 7000 // 아무 말이 없으면 그만 듣는다
const MAX_MS = 60_000

/** 말이 시작되고 끝난 때를 소리 크기로 안다 */
export class Endpoint {
  private floor = 1
  private spoke = 0
  private quiet = 0
  private total = 0
  heard = false

  /** 한 토막을 넣으면 계속 들을지(listen), 다 들었는지(done), 말이 없었는지(empty) 답한다 */
  feed(rms: number, ms: number): 'listen' | 'done' | 'empty' {
    this.total += ms
    // 주변 소음보다 뚜렷이 클 때만 말로 본다. 시작하자마자 말해도 놓치지 않게 상한을 둔다
    this.floor = Math.min(this.floor * 1.0005, Math.max(rms, 0.0005))
    const loud = rms > Math.min(0.03, Math.max(0.006, this.floor * 3.5))
    this.spoke = loud ? this.spoke + ms : 0
    this.quiet = loud ? 0 : this.quiet + ms
    // 달칵하는 짧은 소리는 말로 보지 않는다
    if (this.spoke >= 90) this.heard = true
    if (this.heard && this.quiet >= QUIET_MS) return 'done'
    if (!this.heard && this.total >= WAIT_MS) return 'empty'
    return this.total >= MAX_MS ? 'done' : 'listen'
  }
}

/** 16비트 모노 WAV */
export function toWav(parts: Float32Array[]): Blob {
  const count = parts.reduce((n, p) => n + p.length, 0)
  const view = new DataView(new ArrayBuffer(44 + count * 2))
  const tag = (at: number, s: string) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)))
  tag(0, 'RIFF')
  view.setUint32(4, 36 + count * 2, true)
  tag(8, 'WAVEfmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, RATE, true)
  view.setUint32(28, RATE * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  tag(36, 'data')
  view.setUint32(40, count * 2, true)
  let at = 44
  for (const part of parts)
    for (const v of part) {
      view.setInt16(at, Math.max(-1, Math.min(1, v)) * 32767, true)
      at += 2
    }
  return new Blob([view.buffer], { type: 'audio/wav' })
}

/** 말이 끝날 때까지 듣는다. finish가 울리면 바로 끝내고 보낸다. 말이 없었으면 null */
export async function record(signal: AbortSignal, finish: AbortSignal): Promise<Blob | null> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  })
  const context = new AudioContext({ sampleRate: RATE })
  try {
    signal.throwIfAborted()
    await context.audioWorklet.addModule('/recorder-worklet.js')
    const node = new AudioWorkletNode(context, 'recorder')
    context.createMediaStreamSource(stream).connect(node)
    await context.resume()
    const parts: Float32Array[] = []
    const ears = new Endpoint()
    const spoke = await new Promise<boolean>((resolve, reject) => {
      const stop = () => reject(signal.reason)
      const end = () => resolve(ears.heard)
      signal.addEventListener('abort', stop, { once: true })
      finish.addEventListener('abort', end, { once: true })
      // 마이크를 준비하는 사이에 누른 것도 놓치지 않는다
      if (signal.aborted) stop()
      if (finish.aborted) end()
      node.port.onmessage = ({ data }: MessageEvent<Float32Array>) => {
        parts.push(data)
        const rms = Math.sqrt(data.reduce((s, v) => s + v * v, 0) / data.length)
        const state = ears.feed(rms, (data.length / RATE) * 1000)
        if (state !== 'listen') resolve(state === 'done')
      }
    })
    return spoke ? toWav(parts) : null
  } finally {
    stream.getTracks().forEach((t) => t.stop())
    await context.close()
  }
}
