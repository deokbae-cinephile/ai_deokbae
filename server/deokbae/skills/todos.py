"""할 일. 원본은 vault/02_Areas/할 일/할 일.md의 체크 목록"""

import re
from datetime import date

from .. import dates, store, vault
from .registry import Answer, day, josa, skill

_LINE = re.compile(r"\s*[-*] \[( |x|X)\]\s+(.+?)\s*$")
_DUE = re.compile(r"\s*\(기한:\s*(\d{4}-\d{2}-\d{2})\)")
_DONE = re.compile(r"\s*\(끝낸 날:\s*(\d{4}-\d{2}-\d{2})\)")


def path():
    return vault.area("할 일")


def everything() -> list[dict]:
    items = []
    for line in vault.read(path()):
        m = _LINE.fullmatch(line)
        if not m:
            continue
        due, done = _DUE.search(m[2]), _DONE.search(m[2])
        items.append(
            {
                "text": _DONE.sub("", _DUE.sub("", m[2])).strip(),
                "due": due[1] if due else "",
                "done": m[1] != " ",
                "done_on": done[1] if done else "",
                "line": line,
            }
        )
    return items


def open_items() -> list[dict]:
    """안 끝낸 일. 기한이 있는 것부터 가까운 순"""
    return sorted((t for t in everything() if not t["done"]), key=lambda t: (not t["due"], t["due"]))


def add(text: str, due: str = "") -> str:
    text = re.sub(r"\s+", " ", text).strip()[:200]
    vault.append_under(
        path(), "할 일", f"- [ ] {text}" + (f" (기한: {due})" if due else ""), [*vault.header("Area", "개인/할일"), "# 할 일"]
    )
    return text


def mark(line: str, done: bool) -> bool:
    m = _LINE.fullmatch(line)
    if not m:
        return False
    text = _DONE.sub("", m[2]).strip()
    return vault.replace_line(path(), line, f"- [x] {text} (끝낸 날: {store.now():%Y-%m-%d})" if done else f"- [ ] {text}")


def postpone(line: str, to: date) -> bool:
    """기한을 바꾼다"""
    m = _LINE.fullmatch(line)
    return bool(m) and vault.replace_line(path(), line, f"- [ ] {_DUE.sub('', m[2]).strip()} (기한: {to.isoformat()})")


def remove(line: str) -> bool:
    return bool(_LINE.fullmatch(line)) and vault.replace_line(path(), line, None)


def card(title: str = "할 일") -> dict:
    return {"kind": "todos", "title": title, "items": open_items()[:30]}


@skill(
    "할 일 목록에 넣는다. 정해진 시각에 알려 달라는 말이면 remind를 쓴다",
    ("text",),
    text="할 일(짧게)",
    due="기한 YYYY-MM-DD(말하지 않았으면 비움)",
)
def add_todo(text: str, due: str = "") -> Answer:
    limit = day(due, "기한") if due else None
    text = add(text, limit.isoformat() if limit else "")
    until = f" {dates.spoken(limit, store.now().date())}까지야." if limit else ""
    return Answer(say=f"{josa(text, '을', '를')} 할 일에 넣었어.{until}", cards=[card()])


@skill("할 일 목록을 보여 준다")
def list_todos() -> Answer:
    items = open_items()
    if not items:
        return Answer(say="남은 할 일이 없어.")
    more = f" 외 {len(items) - 3}건" if len(items) > 3 else ""
    return Answer(
        say=f"할 일이 {len(items)}건 남았어. {josa(', '.join(t['text'] for t in items[:3]) + more, '이야', '야')}.", cards=[card()]
    )


@skill("할 일을 끝냈다고 표시한다. '우유 샀어'처럼 목록의 일을 마쳤다는 말에도 쓴다", ("text",), text="끝낸 일의 핵심 낱말")
def finish_todo(text: str) -> Answer:
    key = text.replace(" ", "")
    items = open_items()
    found = [t for t in items if key in t["text"].replace(" ", "")]
    if not found:
        # '우유 샀어' → '우유 사기': 첫 낱말로 한 번 더 찾는다
        first = text.split()[0]
        found = [t for t in items if len(first) > 1 and first in t["text"]]
    if not found:
        return Answer(say=f"할 일에서 {josa(text, '을', '를')} 찾지 못했어.", cards=[card()] if items else [])
    if len(found) > 1:
        return Answer(
            say="비슷한 일이 여러 개야. 화면에서 끝낸 것을 눌러 줘.",
            cards=[{"kind": "todos", "title": "끝낸 일 고르기", "items": found}],
        )
    if not mark(found[0]["line"], True):
        return Answer(say="그 사이 목록이 바뀌었어. 다시 말해 줘.", cards=[card()])
    return Answer(say=f"{josa(found[0]['text'], '을', '를')} 끝냈다고 표시했어.", cards=[card()] if len(items) > 1 else [])
