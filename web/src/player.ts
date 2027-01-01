/** 답의 소리를 온 차례대로 이어 튼다 */
export class Player {
  private context: AudioContext | null = null
  private meter: AnalyserNode | null = null
  private now: AudioBufferSourceNode | null = null
  private line: Promise<void> = Promise.resolve()
  private turn = 0

  private open() {
    if (!this.context || !this.meter) {
      this.context = new AudioContext()
      this.meter = this.context.createAnalyser()
      this.meter.fftSize = 512
      this.meter.connect(this.context.destination)
    }
    return { context: this.context, meter: this.meter }
  }

  add(wav: string, started: () => void): void {
    const turn = this.turn
    const { context, meter } = this.open()
    const bytes = Uint8Array.from(atob(wav), (c) => c.charCodeAt(0))
    const sound = context.decodeAudioData(bytes.buffer)
    this.line = this.line.then(async () => {
      const buffer = await sound.catch(() => null)
      if (!buffer || turn !== this.turn) return
      await context.resume()
      if (turn !== this.turn) return // 재개를 기다리는 사이에 멈췄다
      await new Promise<void>((resolve) => {
        const source = context.createBufferSource()
        source.buffer = buffer
        source.connect(meter)
        source.onended = () => resolve()
        source.start()
        this.now = source
        started()
      })
      this.now = null
    })
  }

  /** 맡긴 소리가 모두 끝날 때까지 기다린다 */
  done = () => this.line

  stop(): void {
    this.turn++
    this.now?.stop()
  }

  /** 지금 나는 소리의 크기(0~1). 입을 움직이는 데 쓴다 */
  level = (): number => {
    if (!this.meter || !this.now) return 0
    const wave = new Float32Array(this.meter.fftSize)
    this.meter.getFloatTimeDomainData(wave)
    return Math.min(1, Math.sqrt(wave.reduce((s, v) => s + v * v, 0) / wave.length) * 5)
  }
}
