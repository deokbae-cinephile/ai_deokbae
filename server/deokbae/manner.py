"""덕배의 말버릇: 사용자에게 어떤 호칭도 붙이지 않는다. 모델이 지시를 어겨도 나가기 전에 여기서 뺀다"""

import re

from . import store

_CALLS = [
    "사용자님",
    "주인님",
    "고객님",
    "선생님",
    "회원님",
    "동생아",
    "동생",
    "아우야",
    "아우",
    "친구야",
    "얘야",
    "얘",
    "야",
    "너",
    "자네",
    "당신",
    "형님",
    "형",
]
# 문장 안에서 상대를 가리키는 말. '너무', '너희', '네 개'처럼 다른 낱말은 건드리지 않는다
_YOU = re.compile(
    r"(?<![가-힣\w])(?:너|자네|당신|사용자님|사용자)(?:는|은|가|이|를|을|도|만|의|에게|한테|랑|하고|보고|더러)?\s+|(?<![가-힣\w])(?:넌|널|네가|니가|네게)\s+"
)
# 모델이 우리말 뒤에 덧붙이는 영어 풀이
_ENGLISH = re.compile(r"\s*\([A-Za-z][A-Za-z ]*\)")
# 문장이 끝난 자리. '3.5'나 '1.'에서 끊지 않는다
END = re.compile(r"(?<=[가-힣)\"'”’])[.!?…]+(?=\s|$)|\n+")


def _names() -> str:
    """부르는 말 목록. 설정에 적어 둔 이름은 '이름아', '이름 씨'까지 뺀다"""
    names = [re.escape(c) for c in _CALLS]
    if name := store.settings()["my_name"].strip():
        names = [rf"{re.escape(name)}(?:\s?님|\s?씨|이형|이|아|야)?", *names]
    return "|".join(names)


def _hailing() -> str:
    """부를 때만 쓰는 모양"""
    name = re.escape(store.settings()["my_name"].strip())
    return "|".join(
        [*([rf"{name}(?:\s?님|\s?씨|이형|아|야)"] if name else []), "동생아", "아우야", "친구야", "얘야", "주인님", "사용자님", "고객님"]
    )


def clean(sentence: str) -> str:
    """한 문장에서 부르는 말을 뺀다. 일정이나 문서에 들어 있는 이름은 부르는 말이 아니므로 둔다"""
    names = _names()
    lead = sentence[: len(sentence) - len(sentence.lstrip())]
    body = sentence.strip()
    # "유리야, 내일…", "응, 유리야. …"처럼 쉼표나 부호로 떨어진 것만 부르는 말로 본다
    body = re.sub(rf"^(?:{names})\s*[,!~]+\s*", "", body)
    # 부르기만 한 문장("유리야.")도 뺀다. "동생."처럼 물음에 답한 말일 수 있는 것은 둔다
    body = re.sub(rf"^(?:{_hailing()})\s*[.?…]+\s*", "", body)
    body = re.sub(rf",\s*(?:{names})\s*(?=[,.!?~…]|$)", "", body)
    body = _ENGLISH.sub("", _YOU.sub("", body))
    return lead + body if body.strip(" ,.!?~…") else ""


class Filter:
    """조각으로 오는 답을 문장이 끝날 때까지 모았다가, 부르는 말을 빼고 내보낸다"""

    def __init__(self) -> None:
        self.buffer = ""

    def feed(self, text: str) -> str:
        self.buffer += text
        out = ""
        while m := END.search(self.buffer):
            # 조각이 문장 부호에서 끊겼으면 뒤가 더 올 수 있어 기다린다
            if m.end() == len(self.buffer) and "\n" not in m[0]:
                break
            out += clean(self.buffer[: m.end()])
            self.buffer = self.buffer[m.end() :]
        return out

    def finish(self) -> str:
        out, self.buffer = clean(self.buffer), ""
        return out


# 덕배를 부르는 말. '형'만으로는 친형 이야기일 수 있어 쉼표로 떨어진 것만 뺀다
_HEY = re.compile(r"^\s*(?:덕배\s?(?:형|야)(?![가-힣])\s*[,.!?~]*\s*|형\s*[,.!?~]+\s*)+")
_HEY_END = re.compile(r"(?:\s*,\s*형|\s*,?\s*덕배\s?형)\s*(?=[.!?~]*$)")


def without_call(text: str) -> str:
    """'덕배형, 내일 일정 뭐 있어?' → '내일 일정 뭐 있어?'. 부르기만 했으면 그대로 둔다"""
    bare = _HEY_END.sub("", _HEY.sub("", text)).strip()
    return bare if bare.strip(" .,!?~") else text
