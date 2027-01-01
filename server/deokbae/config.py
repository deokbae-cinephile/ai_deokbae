"""경로와 실행 설정. 기기마다 다른 값은 저장소 맨 위 .env나 환경변수로 바꾼다"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_env() -> None:
    """맨 위 .env의 `이름=값`을 읽는다 (이미 정해진 환경변수는 그대로 둔다)"""
    try:
        lines = (ROOT / ".env").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        name, found, value = line.partition("=")
        if found and not name.strip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("'\""))


_load_env()


def _path(name: str, default: Path) -> Path:
    return Path(os.getenv(name) or default).expanduser()


# 개인 자료. 둘 다 커밋하지 않는다 (.gitignore)
DATA_DIR = _path("DEOKBAE_DATA", ROOT / "data")
VAULT_DIR = _path("DEOKBAE_VAULT", ROOT / "vault")
WEB_DIR = _path("DEOKBAE_WEB", ROOT / "web" / "dist")
VOICE_BIN = _path("DEOKBAE_VOICE", ROOT / "voice" / "build" / "deokbae-voice")
# 덕배 목소리: 도우미를 돌릴 파이썬, 모델, 본 목소리(같은 이름의 .txt에 대사)
TTS_PYTHON = _path("DEOKBAE_TTS_PYTHON", ROOT / "voice" / "venv" / "bin" / "python")
TTS_MODEL = os.getenv("DEOKBAE_TTS_MODEL") or "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit"
TTS_SAMPLE = _path("DEOKBAE_TTS_SAMPLE", DATA_DIR / "voice-ref" / "deokbae.wav")
BACKUP_DIR = _path("DEOKBAE_BACKUP", ROOT.parent / "ai_deokbae-backup")
PORT = int(os.getenv("DEOKBAE_PORT") or 8790)

LLM_URL = os.getenv("DEOKBAE_LLM_URL") or "http://127.0.0.1:1234/v1"
LLM_MODEL = os.getenv("DEOKBAE_LLM_MODEL") or "qwen4-35b-a3b-mlx"
