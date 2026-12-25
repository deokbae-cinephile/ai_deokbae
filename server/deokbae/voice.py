"""듣기(맥 내장 받아쓰기)와 말하기(맥 내장 목소리). 모두 이 맥 안에서 처리한다"""

import asyncio
import io
import re
import tempfile
import wave
from pathlib import Path

from . import config

# 설정에 보이는 이름 → say에 넘기는 이름
VOICES = {
    "Reed": "Reed (한국어(한국))",
    "Eddy": "Eddy (한국어(한국))",
    "Rocko": "Rocko (한국어(한국))",
    "Grandpa": "Grandpa (한국어(한국))",
    "Yuna": "Yuna",
}
MAX_SECONDS = 120


class VoiceError(RuntimeError):
    """사용자에게 그대로 보여도 되는 음성 오류"""


async def _run(*cmd: str, limit: float) -> bytes:
    try:
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    except OSError as e:
        raise VoiceError("음성 도우미가 없어요. `./scripts/deokbae setup`을 실행해 주세요.") from e
    try:
        out, err = await asyncio.wait_for(proc.communicate(), limit)
    except (TimeoutError, asyncio.CancelledError) as e:
        proc.kill()
        await proc.wait()
        if isinstance(e, asyncio.CancelledError):
            raise
        raise VoiceError("음성 처리가 너무 오래 걸려요.") from e
    if proc.returncode:
        raise VoiceError((err.decode(errors="replace").strip() or "음성을 처리하지 못했어요.")[:200])
    return out


def seconds(audio: bytes) -> float:
    """WAV인지 확인하고 길이를 잰다"""
    try:
        with wave.open(io.BytesIO(audio)) as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, EOFError, ZeroDivisionError) as e:
        raise VoiceError("소리 파일을 읽지 못했어요.") from e


async def listen(audio: bytes) -> str:
    """녹음을 글로 바꾼다. 녹음은 이 함수가 끝나면 지워진다"""
    length = seconds(audio)
    if length > MAX_SECONDS:
        raise VoiceError(f"한 번에 {MAX_SECONDS // 60}분까지 들을 수 있어요.")
    if length < 0.2:
        return ""
    with tempfile.TemporaryDirectory(prefix="deokbae-") as folder:
        path = Path(folder) / "in.wav"
        path.write_bytes(audio)
        return (await _run(str(config.VOICE_BIN), str(path), limit=60)).decode().strip()


def speakable(text: str) -> str:
    """소리로 읽을 글: 주소·꾸밈 기호를 빼고 읽기 어색한 표기를 푼다"""
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_`#>|~]+", "", text)
    text = re.sub(r"(-?\d+(?:\.\d+)?)\s*°C?", lambda m: ("영하 " + m[1][1:] if m[1].startswith("-") else m[1]) + "도", text)
    text = re.sub(r"(\d+)\s*%", r"\1퍼센트", text)
    # 이모지 등 읽지 못하는 글자
    text = re.sub(r"[^\w\s가-힣.,!?~()'\"“”‘’:%/+-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


async def speak(text: str, name: str) -> bytes:
    """글을 WAV로 읽는다. 읽을 것이 없으면 빈 값"""
    text = speakable(text)
    if not re.search(r"[\w가-힣]", text):
        return b""
    with tempfile.TemporaryDirectory(prefix="deokbae-") as folder:
        out = Path(folder) / "out.wav"
        script = Path(folder) / "in.txt"
        # 글은 파일로 넘긴다: '-'로 시작하는 글을 say가 옵션으로 읽지 않게
        script.write_text(text, encoding="utf-8")
        chosen = VOICES.get(name, VOICES["Reed"])
        await _run("say", "-v", chosen, "-o", str(out), "--data-format=LEI16@22050", "-f", str(script), limit=60)
        return out.read_bytes()
