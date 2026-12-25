// 맥 내장 받아쓰기를 부르는 도우미. 사용법: deokbae-voice <소리 파일>  → 받아쓴 글을 표준 출력으로 낸다.
// 소리는 이 맥 안에서만 처리하고 어디에도 보내지 않는다. macOS 26 이상.
import AVFoundation
import Foundation
import Speech

func fail(_ message: String) -> Never {
  FileHandle.standardError.write(Data((message + "\n").utf8))
  exit(1)
}

guard CommandLine.arguments.count == 2 else { fail("사용법: deokbae-voice <소리 파일>") }
let korean = Locale(identifier: "ko_KR")
let transcriber = SpeechTranscriber(locale: korean, preset: .transcription)

do {
  // 새 맥에는 한국어 받아쓰기 자료가 없을 수 있어 처음 한 번 받는다
  if let request = try await AssetInventory.assetInstallationRequest(supporting: [transcriber]) {
    try await request.downloadAndInstall()
  }
  let file = try AVAudioFile(forReading: URL(fileURLWithPath: CommandLine.arguments[1]))
  let analyzer = SpeechAnalyzer(modules: [transcriber])
  async let text = transcriber.results.reduce("") { $0 + String($1.text.characters) }
  if let last = try await analyzer.analyzeSequence(from: file) {
    try await analyzer.finalizeAndFinish(through: last)
  } else {
    await analyzer.cancelAndFinishNow()  // 소리가 비어 있다
  }
  print(try await text.trimmingCharacters(in: .whitespacesAndNewlines))
} catch {
  fail("받아쓰기 실패: \(error.localizedDescription)")
}
