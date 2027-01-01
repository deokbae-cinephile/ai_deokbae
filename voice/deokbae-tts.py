"""덕배 목소리로 읽는 도우미. 모델을 켜 둔 채 표준 입력에서 한 줄씩 받아 WAV를 만든다

받는 줄: {"text": 읽을 글, "out": 만들 WAV 경로}, 답하는 줄: {"ok": true} 또는 {"error": 까닭}
쓰는 법: python deokbae-tts.py <모델 이름> <본 목소리 WAV> (본의 대사는 같은 이름의 .txt)
"""

import json
import os
import sys
import wave
from pathlib import Path

import numpy as np

# 라이브러리가 찍는 글이 답하는 줄에 섞이지 않게, 원래 표준 출력은 따로 챙기고 나머지는 오류 출력으로 돌린다
reply = os.fdopen(os.dup(1), "w", encoding="utf-8")
os.dup2(2, 1)

import mlx.core as mx  # noqa: E402
from mlx_audio.tts.utils import load  # noqa: E402

# 담담한 억양의 값. 높이면 억양이 커지고 낮추면 밋밋해진다
TEMPERATURE = 0.9
SEED = 2100


def send(**message) -> None:
    print(json.dumps(message, ensure_ascii=False), file=reply, flush=True)


def read(model, text: str, sample: Path, script: str, out: str) -> None:
    # 같은 문장은 늘 같은 소리로 읽는다
    mx.random.seed(SEED)
    # 1초에 12.5토큰. 짧은 글에서 모델이 멈추지 못하고 계속 읽는 일을 막는다
    limit = 50 + len(text) * 6
    parts = list(
        model.generate(text=text, ref_audio=str(sample), ref_text=script, lang_code="korean", temperature=TEMPERATURE, max_tokens=limit)
    )
    sound = np.concatenate([np.array(p.audio).reshape(-1) for p in parts]).astype(np.float64)
    # 문장마다 크기가 들쭉날쭉하지 않게 맞춘다
    sound *= 0.9 / max(float(np.abs(sound).max()), 1e-6)
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(parts[0].sample_rate)
        w.writeframes((sound * 32767).astype("<i2").tobytes())


def main() -> None:
    sample = Path(sys.argv[2])
    script = sample.with_suffix(".txt").read_text(encoding="utf-8").strip()
    model = load(sys.argv[1])
    send(ok=True)
    for line in sys.stdin:
        try:
            job = json.loads(line)
            read(model, job["text"], sample, script, job["out"])
            send(ok=True)
        except Exception as e:  # 한 문장이 실패해도 도우미는 계속 산다
            send(error=str(e)[:200] or type(e).__name__)


if __name__ == "__main__":
    main()
