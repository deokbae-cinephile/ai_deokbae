"""사용자에 대한 기억. 원본은 vault/02_Areas/기억/기억.md"""

import re

from .. import store, vault
from .registry import Answer, skill

TOPICS = ("취향", "사람", "장소", "물건", "생활")
_LINE = re.compile(r"- (?!~~)(.+?) \((\d{4}-\d{2}-\d{2})\)\s*")
# 적어 두면 안 되는 것: 비밀번호, 주민등록번호, 카드·계좌 번호, 자세한 주소
_SECRET = re.compile(
    r"비밀\s*번호|비번|패스워드|password|인증\s*번호|주민\s*(등록)?\s*번호|\d{6}\s*-\s*[1-8]\d{6}|(?:\d[ -]?){11,}|계좌|카드\s*번호"
    # 도로명 주소: '행복로25길', '행복길 30'. '학교로 10분'처럼 단위가 붙은 말은 뺀다
    r"|[가-힣](?<!으)(?:로|길)\s?\d+(?!\d|\s*(?:분|시|일|월|년|명|개|번|원|킬|미터|km|m))|\d+\s*동\s*\d+\s*호"
    # 지번 주소: '가상동 12-3', '가상리 45번지'
    r"|[가-힣](?:동|리|가)\s?(?:산\s?)?\d+(?:\s?-\s?\d+|\s?번지)",
    re.IGNORECASE,
)


def secret(text: str) -> bool:
    return bool(_SECRET.search(text))


def everything() -> list[dict]:
    topic, found = "", []
    for line in vault.read(vault.area("기억")):
        if line.startswith("#"):
            topic = line.lstrip("# ").strip()
        elif m := _LINE.fullmatch(line):
            found.append({"topic": topic, "text": m[1], "line": line})
    return found


def _same(text: str) -> str:
    return re.sub(r"[\s.,!?]", "", text)


def add(text: str, topic: str = "", old: str = "") -> str | None:
    """기억을 더하고 그 줄을 돌려준다. 바뀐 내용이면 옛 줄(old)에 취소선을 긋는다. 이미 있거나 적으면 안 되면 None"""
    text = vault.cell(text).rstrip(".")[:150]
    if len(text) < 2 or secret(text) or any(_same(m["text"]) == _same(text) for m in everything()):
        return None
    if old and any(m["line"] == old for m in everything()):
        vault.replace_line(vault.area("기억"), old, f"- ~~{old[2:].strip()}~~")
    line = f"- {text} ({store.now():%Y-%m-%d})"
    vault.append_under(vault.area("기억"), topic if topic in TOPICS else "생활", line, [*vault.header("Area", "개인/기억"), "# 기억"])
    return line


_AVOID = re.compile(r"([가-힣]{1,10}?)(?:을|를|은|는|이|가)?\s*(?:알레르기|(?:전혀\s*)?(?:못|안)\s*먹|먹지\s*(?:않|못)|싫어)")


def avoids() -> list[str]:
    """못 먹거나 싫어한다고 기억한 것. 추천에서 뺀다"""
    return [m[1] for item in everything() for m in _AVOID.finditer(item["text"]) if len(m[1]) > 1]


_LIKE = re.compile(r"([가-힣]{2,10}?)(?:을|를|은|는|이|가)?\s*(?:아주|정말|제일|가장|많이)?\s*(?:좋아|즐겨)")


def likes() -> list[str]:
    """좋아한다고 기억한 것. 최근에 기억한 것부터"""
    return [m[1] for item in reversed(everything()) for m in _LIKE.finditer(item["text"])]


def remove(line: str) -> bool:
    """방금 한 기억을 없던 일로 한다. 바꾸며 그은 취소선은 되돌리지 않는다"""
    return bool(_LINE.fullmatch(line)) and vault.replace_line(vault.area("기억"), line, None)


def card(line: str) -> dict:
    return {"kind": "memory", "title": "기억했어", "text": _LINE.fullmatch(line)[1], "line": line}  # type: ignore[index]


@skill(
    "사용자가 '기억해 줘'라고 직접 부탁한 사실을 기억한다",
    ("text",),
    text="기억할 사실 한 문장(예: 커피를 마시지 않음)",
    topic="취향·사람·장소·물건·생활 중 하나",
)
def remember(text: str, topic: str = "") -> Answer:
    if secret(text):
        return Answer(say="비밀번호나 번호, 자세한 주소는 적어 두지 않아.")
    line = add(text, topic)
    return Answer(say="기억할게.", cards=[card(line)]) if line else Answer(say="이미 기억하고 있어.")
