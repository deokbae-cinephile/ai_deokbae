"""개인 문서(vault) 읽기와 쓰기. 사람이 Obsidian에서 함께 고치므로, 고칠 때는 해당 줄만 바꾼다. 형식은 documents/DATA-FORMAT.md"""

import os
import re
import threading
import unicodedata
from datetime import date
from pathlib import Path

from . import config, store

_lock = threading.RLock()
AREAS = "02_Areas"


def area(name: str) -> Path:
    return config.VAULT_DIR / AREAS / name / f"{name}.md"


def monthly(name: str, month: str) -> Path:
    return config.VAULT_DIR / AREAS / name / f"{month}.md"


def inside(relative: str) -> Path | None:
    """vault 안의 실제 파일인지 확인한 경로 (../나 링크로 밖을 읽지 못하게)"""
    root = config.VAULT_DIR.resolve()
    # 맥이 한글 파일 이름을 풀어 쓴 모양으로 저장했을 수 있어 둘 다 본다
    for name in (relative, unicodedata.normalize("NFD", relative), unicodedata.normalize("NFC", relative)):
        path = (root / name).resolve()
        if path.is_relative_to(root) and path.is_file() and not any(p.startswith(".") for p in path.relative_to(root).parts):
            return path
    return None


def read(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []


def write(path: Path, lines: list[str]) -> None:
    """다 쓴 파일로 한 번에 바꾼다 (쓰다가 꺼져도 원본이 깨지지 않게)"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")
    os.replace(temp, path)


def header(kind: str, tag: str, topic: str = "개인") -> list[str]:
    return ["---", f"분류: {kind}", f"주제: {topic}", f"날짜: {store.now():%Y-%m-%d}", f"태그: [{tag}]", "---", ""]


def cell(value: object) -> str:
    """표 한 칸에 넣을 글 (칸과 줄을 깨는 글자를 바꾼다)"""
    return re.sub(r"\s+", " ", str(value if value is not None else "")).replace("|", "/").strip()


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _span(lines: list[str], title: str) -> tuple[int, int] | None:
    """제목 아래 첫 표의 줄 범위. title이 비면 문서의 첫 표"""
    start = 0
    if title:
        head = _heading(lines, title)
        if head is None:
            return None
        start = head + 1
    for i in range(start, len(lines)):
        if title and lines[i].startswith("#"):
            return None
        if lines[i].lstrip().startswith("|"):
            end = next((n for n in range(i, len(lines)) if not lines[n].lstrip().startswith("|")), len(lines))
            return i, end
    return None


def _heading(lines: list[str], title: str) -> int | None:
    return next((i for i, line in enumerate(lines) if line.startswith("#") and line.lstrip("# ").strip() == title), None)


def table(lines: list[str], title: str = "") -> list[tuple[int, dict[str, str]]]:
    """표의 (줄 번호, 칸 이름 → 값)"""
    span = _span(lines, title)
    if not span:
        return []
    names = _cells(lines[span[0]])
    rows = ((i, _cells(lines[i])) for i in range(span[0] + 1, span[1]))
    return [
        (i, dict(zip(names, cells + [""] * len(names), strict=False)))
        for i, cells in rows
        if not all(re.fullmatch(r":?-+:?", c) for c in cells)
    ]


def add_row(path: Path, title: str, names: list[str], values: list[object], start: list[str]) -> None:
    """표 끝에 한 줄을 더한다. 문서나 표가 없으면 만든다"""
    with _lock:
        lines = read(path) or list(start)
        row = "| " + " | ".join(cell(v) for v in values) + " |"
        if span := _span(lines, title):
            kept = _cells(lines[span[0]])
            # 예전에 만든 표에 없는 칸은 끝에 더하고, 값은 표의 칸 차례에 맞춘다
            added = [n for n in names if n not in kept]
            if added and set(names) & set(kept):
                for i in range(*span):
                    lines[i] = lines[i].rstrip().rstrip("|").rstrip() + (
                        "|" + "---|" * len(added)
                        if i == span[0] + 1
                        else " | " + " | ".join(added if i == span[0] else [""] * len(added)) + " |"
                    )
                kept += added
            given = dict(zip(names, values, strict=False))
            if set(names) <= set(kept):
                row = "| " + " | ".join(cell(given.get(n, "")) for n in kept) + " |"
            lines.insert(span[1], row)
        else:
            new = ["| " + " | ".join(names) + " |", "|" + "---|" * len(names), row]
            head = _heading(lines, title) if title else None
            if head is not None:
                lines[head + 1 : head + 1] = new
            else:
                # 머리말(front matter)과 본문 뒤에 만든다
                lines += [*([""] if lines and lines[-1].strip() else []), *([f"## {title}"] if title else []), *new]
        write(path, lines)


def replace_line(path: Path, old: str, new: str | None) -> bool:
    """내용이 그대로인 줄만 바꾸거나(new) 지운다(None). 그 사이 사람이 고쳤으면 건드리지 않는다"""
    with _lock:
        lines = read(path)
        if old not in lines:
            return False
        i = lines.index(old)
        lines[i : i + 1] = [] if new is None else [new]
        write(path, lines)
        return True


def append_under(path: Path, title: str, line: str, start: list[str]) -> None:
    """제목 아래 목록 끝에 한 줄을 더한다"""
    with _lock:
        lines = read(path) or list(start)
        head = next((i for i, x in enumerate(lines) if x.startswith("#") and x.lstrip("# ").strip() == title), None)
        if head is None:
            lines += ["", f"## {title}"]
            head = len(lines) - 1
        end = next((i for i in range(head + 1, len(lines)) if lines[i].startswith("#")), len(lines))
        while end > head + 1 and not lines[end - 1].strip():
            end -= 1
        lines.insert(end, line)
        write(path, lines)


def new_note(text: str, source: str = "", images: list[str] | None = None) -> Path:
    """00_Inbox에 새 메모를 만든다. 이미 있는 이름이면 번호를 붙인다"""
    now = store.now()
    first = re.sub(r'[\\/:*?"<>|#^\[\]\n\r]+', " ", text).split()
    title = " ".join(first)[:30].strip(" .") or "메모"
    folder = config.VAULT_DIR / "00_Inbox"
    with _lock:
        path, n = folder / f"{now:%Y-%m-%d %H%M} {title}.md", 2
        while path.exists():
            path, n = folder / f"{now:%Y-%m-%d %H%M} {title} {n}.md", n + 1
        body = [*header("Inbox", "개인/메모"), text.strip()]
        body += [f"\n![[{name}]]" for name in images or []]
        write(path, [*body, *(["", f"출처: {source}"] if source else [])])
    return path


def words() -> dict[str, list[str]]:
    """낱말 목록: 바른 낱말 → 틀리게 적히는 모양들"""
    found: dict[str, list[str]] = {}
    for line in read(area("낱말")):
        m = re.fullmatch(r"\s*[-*]\s+([^()]+?)\s*(?:\(틀리게 적힘:\s*(.+)\))?\s*", line)
        if m:
            found[m[1]] = [w.strip() for w in (m[2] or "").split(",") if w.strip()]
    return found


def parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None
