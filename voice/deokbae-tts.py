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
# 말 빠르기(1이면 모델이 읽은 그대로)와 문장 끝에서 쉬는 시간(초)
SPEED = 0.92
PAUSE = 0.5


def send(**message) -> None:
    print(json.dumps(message, ensure_ascii=False), file=reply, flush=True)


def trim(x: np.ndarray, rate: int) -> np.ndarray:
    """앞뒤의 침묵을 걷는다. 모델이 남기는 길이가 문장마다 달라 쉼이 들쭉날쭉해진다"""
    step = rate // 100
    loud = np.sqrt([np.mean(x[i : i + step] ** 2) for i in range(0, len(x), step)])
    on = np.flatnonzero(loud > loud.max() * 0.04)
    # 첫소리와 말끝의 여린 소리가 잘리지 않게 조금 남긴다
    return x[max(0, on[0] - 4) * step : (on[-1] + 9) * step] if len(on) else x


def slow(x: np.ndarray, rate: int, speed: float) -> np.ndarray:
    """높이는 두고 길이만 늘린다(WSOLA). 짧은 토막을 파형이 가장 잘 맞는 자리에서 겹쳐 잇는다"""
    size = int(0.04 * rate) // 2 * 2
    half, reach = size // 2, int(0.012 * rate)
    window = np.hanning(size + 1)[:size]
    x = np.concatenate([np.zeros(reach), x, np.zeros(size + 2 * reach)])
    count = int((len(x) - size - 2 * reach - half) / speed / half)
    y = np.zeros(count * half + size)
    at = reach
    for i in range(count):
        if i:
            want = x[at + half : at + half + size]
            start = int(i * half * speed)
            near = x[start : start + size + 2 * reach]
            if len(want) < size or len(near) < size + 2 * reach:
                break
            power = np.convolve(near**2, np.ones(size), "valid")
            at = start + int(np.argmax(np.correlate(near, want, "valid") / np.sqrt(power + 1e-9)))
        y[i * half : i * half + size] += x[at : at + size] * window
    return y


def read(model, text: str, sample: Path, script: str, out: str) -> None:
    # 같은 문장은 늘 같은 소리로 읽는다
    mx.random.seed(SEED)
    # 1초에 12.5토큰. 짧은 글에서 모델이 멈추지 못하고 계속 읽는 일을 막는다
    limit = 50 + len(text) * 6
    parts = list(
        model.generate(text=text, ref_audio=str(sample), ref_text=script, lang_code="korean", temperature=TEMPERATURE, max_tokens=limit)
    )
    sound = np.concatenate([np.array(p.audio).reshape(-1) for p in parts]).astype(np.float64)
    rate = parts[0].sample_rate
    sound = trim(sound, rate)
    if SPEED != 1:
        sound = slow(sound, rate, SPEED)
    # 문장마다 크기가 들쭉날쭉하지 않게 맞춘다
    sound *= 0.9 / max(float(np.abs(sound).max()), 1e-6)
    sound = np.concatenate([sound, np.zeros(int(PAUSE * rate))])
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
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
