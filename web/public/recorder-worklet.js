// 마이크 소리를 그대로 화면 쪽으로 넘긴다
class Recorder extends AudioWorkletProcessor {
  process(inputs) {
    const sound = inputs[0]?.[0]
    if (sound) this.port.postMessage(sound.slice())
    return true
  }
}
registerProcessor('recorder', Recorder)
