"""덕배 목소리 도우미와 주고받기. 모델 대신 같은 약속을 지키는 가짜 도우미를 쓴다"""

import asyncio
import sys
from pathlib import Path

import pytest

from deokbae import config, voice

FAKE = """
import json, sys, time
print(json.dumps({"ok": True}), flush=True)
for line in sys.stdin:
    job = json.loads(line)
    if job["text"] == "실패":
        print(json.dumps({"error": "못 읽음"}), flush=True)
        continue
    time.sleep(0.2)
    open(job["out"], "w").write(job["text"])
    print(json.dumps({"ok": True}), flush=True)
"""


@pytest.fixture
def talker(tmp_path, monkeypatch):
    (tmp_path / "voice").mkdir()
    (tmp_path / "voice" / "deokbae-tts.py").write_text(FAKE)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "TTS_PYTHON", sys.executable)
    new = voice.Talker()
    monkeypatch.setattr(voice, "talker", new)

    async def built_in(*cmd, limit):
        # say가 만들 파일을 대신 쓴다
        Path(cmd[cmd.index("-o") + 1]).write_text("내장")  # noqa: ASYNC240
        return b""

    monkeypatch.setattr(voice, "_run", built_in)
    yield new
    new.close()


async def test_문장마다_제_소리를_돌려주고_도우미는_한_번만_켠다(talker):
    first = await voice.speak("하나", "Deokbae")
    proc = talker.proc
    assert [first.decode(), *[b.decode() for b in await asyncio.gather(voice.speak("둘", "Deokbae"), voice.speak("셋", "Deokbae"))]] == [
        "하나",
        "둘",
        "셋",
    ]
    assert talker.proc is proc


async def test_읽다가_멈춰도_다음_문장에_앞_소리가_섞이지_않는다(talker):
    await voice.speak("하나", "Deokbae")
    stopped = asyncio.create_task(voice.speak("멈출 말", "Deokbae"))
    await asyncio.sleep(0.05)
    stopped.cancel()
    with pytest.raises(asyncio.CancelledError):
        await stopped
    assert (await voice.speak("다음", "Deokbae")).decode() == "다음"


async def test_한_문장을_못_읽으면_내장_목소리로_읽고_다음은_덕배로_읽는다(talker):
    assert (await voice.speak("실패", "Deokbae")).decode() == "내장"
    assert (await voice.speak("다음", "Deokbae")).decode() == "다음"


async def test_도우미가_꺼지면_다음_문장에서_다시_켠다(talker):
    await voice.speak("하나", "Deokbae")
    talker.proc.kill()
    await talker.proc.wait()
    assert (await voice.speak("다음", "Deokbae")).decode() == "다음"


async def test_도우미를_설치하지_않았으면_내장_목소리로_읽는다(talker, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TTS_PYTHON", tmp_path / "없음")
    assert (await voice.speak("안녕", "Deokbae")).decode() == "내장"
    assert talker.broken


async def test_다른_목소리를_고르면_도우미를_켜지_않는다(talker):
    assert (await voice.speak("안녕", "Reed")).decode() == "내장"
    assert talker.proc is None
