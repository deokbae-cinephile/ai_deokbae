"""매일 백업. 문서·대화 기록·설정·키를 압축해 본인만 읽게 두고, 다시 풀어 확인한다"""

import io
import os
import sqlite3
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

from . import config, store

KEEP = 30


class BackupError(RuntimeError):
    pass


def files() -> list[Path]:
    return sorted(config.BACKUP_DIR.glob("deokbae-*.tar.gz"))


def make() -> Path:
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = config.BACKUP_DIR / f"deokbae-{store.now():%Y%m%d-%H%M%S}.tar.gz"
    temp = target.with_suffix(".tmp")
    with tempfile.TemporaryDirectory() as folder:
        # 쓰는 중인 DB도 온전히 담기게 SQLite의 백업 기능으로 뜬다
        copy = Path(folder) / "deokbae.db"
        with store.db() as con:
            out = sqlite3.connect(copy)
            con.backup(out)
            out.close()
        with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as raw, tarfile.open(fileobj=raw, mode="w:gz") as tar:
            tar.add(copy, "data/deokbae.db")
            for path, name in (
                (config.DATA_DIR / "push_keys.json", "data/push_keys.json"),
                (config.ROOT / ".env", ".env"),
                # 본 목소리를 잃으면 같은 목소리를 다시 만들 수 없다
                (config.TTS_SAMPLE, "data/voice-ref/deokbae.wav"),
                (config.TTS_SAMPLE.with_suffix(".txt"), "data/voice-ref/deokbae.txt"),
            ):
                if path.is_file():
                    tar.add(path, name)
            if config.VAULT_DIR.is_dir():
                tar.add(config.VAULT_DIR, "vault")
    os.replace(temp, target)
    for old in files()[:-KEEP]:
        old.unlink()
    return target


def check(path: Path) -> dict[str, int]:
    """백업을 실제로 읽어 본다: 문서를 모두 읽고, DB를 풀어 검사한다"""
    documents = 0
    rows = None
    try:
        with tarfile.open(path) as tar, tempfile.TemporaryDirectory() as folder:
            for member in tar:
                if not member.isfile():
                    continue
                body = (tar.extractfile(member) or io.BytesIO()).read()
                if len(body) != member.size:
                    raise BackupError(f"{member.name}이 잘렸어요.")
                documents += member.name.startswith("vault/")
                if member.name == "data/deokbae.db":
                    copy = Path(folder) / "check.db"
                    copy.write_bytes(body)
                    con = sqlite3.connect(copy)
                    try:
                        if con.execute("pragma integrity_check").fetchone()[0] != "ok":
                            raise BackupError("대화 기록이 깨졌어요.")
                        rows = con.execute("select count(*) from messages").fetchone()[0]
                    finally:
                        con.close()
    except (tarfile.TarError, OSError, EOFError, sqlite3.Error) as e:
        raise BackupError(f"백업을 읽지 못했어요: {e}") from e
    if rows is None:
        raise BackupError("백업에 대화 기록이 없어요.")
    return {"documents": documents, "messages": rows}


def last() -> str:
    found = files()
    return datetime.fromtimestamp(found[-1].stat().st_mtime).isoformat(timespec="minutes") if found else ""
