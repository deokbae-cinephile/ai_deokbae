"""듣기(맥 내장 받아쓰기)와 말하기(덕배 목소리, 안 되면 맥 내장 목소리). 모두 이 맥 안에서 처리한다"""

import asyncio
import io
import json
import logging
import os
import re
import tempfile
import wave
from pathlib import Path

from . import config

log = logging.getLogger(__name__)

# 직접 만든 덕배 목소리. 나머지는 맥 내장 목소리
DEOKBAE = "Deokbae"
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
        raise VoiceError("음성 도우미가 없어. `./scripts/deokbae setup`을 실행해 줘.") from e
    try:
        out, err = await asyncio.wait_for(proc.communicate(), limit)
    except (TimeoutError, asyncio.CancelledError) as e:
        proc.kill()
        await proc.wait()
        if isinstance(e, asyncio.CancelledError):
            raise
        raise VoiceError("음성 처리가 너무 오래 걸려.") from e
    if proc.returncode:
        raise VoiceError((err.decode(errors="replace").strip() or "음성을 처리하지 못했어.")[:200])
    return out


def seconds(audio: bytes) -> float:
    """WAV인지 확인하고 길이를 잰다"""
    try:
        with wave.open(io.BytesIO(audio)) as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, EOFError, ZeroDivisionError) as e:
        raise VoiceError("소리 파일을 읽지 못했어.") from e


async def listen(audio: bytes) -> str:
    """녹음을 글로 바꾼다. 녹음은 이 함수가 끝나면 지워진다"""
    length = seconds(audio)
    if length > MAX_SECONDS:
        raise VoiceError(f"한 번에 {MAX_SECONDS // 60}분까지 들을 수 있어.")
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


class Talker:
    """덕배 목소리 도우미(voice/deokbae-tts.py)를 켜 두고 한 문장씩 맡긴다"""

    def __init__(self) -> None:
        self.proc: asyncio.subprocess.Process | None = None
        self.lock = asyncio.Lock()
        # 켜지지 않으면 문장마다 다시 켜느라 늦어지지 않게, 서버를 다시 켤 때까지 쓰지 않는다
        self.broken = False

    def close(self) -> None:
        if self.proc and self.proc.returncode is None:
            self.proc.kill()
        self.proc = None

    async def _reply(self, limit: float) -> None:
        line = await asyncio.wait_for(self.proc.stdout.readline(), limit)
        answer = json.loads(line) if line else {"error": "도우미가 꺼졌어."}
        if "error" in answer:
            raise VoiceError(answer["error"])

    async def _start(self) -> None:
        if self.proc and self.proc.returncode is None:
            return
        try:
            self.proc = await asyncio.create_subprocess_exec(
                str(config.TTS_PYTHON),
                str(config.ROOT / "voice" / "deokbae-tts.py"),
                config.TTS_MODEL,
                str(config.TTS_SAMPLE),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                # 내려받은 모델만 쓰고 인터넷에 묻지 않는다
                env={**os.environ, "HF_HUB_OFFLINE": "1"},
            )
            await self._reply(60)
        except OSError, ValueError, TimeoutError, VoiceError:
            self.broken = True
            self.close()
            raise

    async def _job(self, text: str) -> bytes:
        await self._start()
        with tempfile.TemporaryDirectory(prefix="deokbae-") as folder:
            out = Path(folder) / "out.wav"
            try:
                self.proc.stdin.write((json.dumps({"text": text, "out": str(out)}) + "\n").encode())
                await self.proc.stdin.drain()
                await self._reply(30)
            except OSError, ValueError, TimeoutError:
                # 늦게 온 답이 다음 문장의 답으로 섞이지 않게 도우미를 끈다 (다음 문장에서 다시 켠다)
                self.close()
                raise
            return out.read_bytes()

    async def _try(self, text: str) -> bytes | None:
        # 차례를 기다리는 사이에 앞 문장에서 켜지 못했을 수 있다
        return None if self.broken else await self._job(text)

    async def _alone(self, work) -> bytes | None:
        """한 번에 하나만 맡긴다. 중간에 멈춰도 도우미의 답까지는 받아 순서가 밀리지 않게 한다"""
        async with self.lock:
            job = asyncio.create_task(work())
            try:
                return await asyncio.shield(job)
            except asyncio.CancelledError:
                await asyncio.wait({job})
                # 결과를 쓰지 않아도 오류를 꺼내 둬야 경고가 남지 않는다
                job.exception()
                raise

    async def read(self, text: str) -> bytes | None:
        """덕배 목소리의 WAV. 지금 쓸 수 없으면 None"""
        if self.broken:
            return None
        try:
            return await self._alone(lambda: self._try(text))
        except (OSError, ValueError, TimeoutError, VoiceError) as e:
            log.warning("덕배 목소리를 쓰지 못해 맥 내장 목소리로 읽어요: %s", e or type(e).__name__)
            return None

    async def warm(self) -> None:
        try:
            await self._alone(self._start)
        except (OSError, ValueError, TimeoutError, VoiceError) as e:
            log.warning("덕배 목소리를 켜지 못했어요: %s", e or type(e).__name__)


talker = Talker()


async def speak(text: str, name: str) -> bytes:
    """글을 WAV로 읽는다. 읽을 것이 없으면 빈 값"""
    text = speakable(text)
    if not re.search(r"[\w가-힣]", text):
        return b""
    if name == DEOKBAE and (audio := await talker.read(text)):
        return audio
    with tempfile.TemporaryDirectory(prefix="deokbae-") as folder:
        out = Path(folder) / "out.wav"
        script = Path(folder) / "in.txt"
        # 글은 파일로 넘긴다: '-'로 시작하는 글을 say가 옵션으로 읽지 않게
        script.write_text(text, encoding="utf-8")
        chosen = VOICES.get(name, VOICES["Reed"])
        await _run("say", "-v", chosen, "-o", str(out), "--data-format=LEI16@22050", "-f", str(script), limit=60)
        return out.read_bytes()
