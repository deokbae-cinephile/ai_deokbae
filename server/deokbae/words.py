"""받아쓴 글을 낱말 목록에 맞춰 고친다. 맥 내장 받아쓰기는 목록을 반영하지 않아(2026-12-25 시험) 소리가 비슷한 낱말로 바꾼다"""

import re

_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"
# 받아쓰기가 자주 헷갈리는 소리끼리는 반만 다르다고 본다
_CLOSE = [set(g) for g in ("ㅐㅔㅖㅒ", "ㅙㅚㅞ", "ㄱㄲㅋ", "ㄷㄸㅌ", "ㅂㅃㅍ", "ㅅㅆ", "ㅈㅉㅊ", "ㄴㅁㅇ", "ㅣㅔ", "ㅓㅗ", "ㅜㅡ", "ㅇㅎ")]


def jamo(text: str) -> str:
    """글자를 소리 낱자로 푼다 (빈 첫소리 ㅇ은 남겨 글자 수를 맞춘다)"""
    out = []
    for ch in text:
        code = ord(ch) - 0xAC00
        if 0 <= code < 11172:
            out += [_CHO[code // 588], _JUNG[code % 588 // 28]]
            if code % 28:
                out.append(_JONG[code % 28])
        else:
            out.append(ch.lower())
    return "".join(out)


def distance(a: str, b: str) -> float:
    """두 소리가 다른 정도 (편집 거리, 비슷한 소리는 0.5)"""
    row = [float(i) for i in range(len(b) + 1)]
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], float(i)
        for j, y in enumerate(b, 1):
            cost = 0.0 if x == y else 0.5 if any(x in g and y in g for g in _CLOSE) else 1.0
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + cost)
    return row[-1]


def _limit(sound: str) -> float:
    """이만큼까지 다르면 같은 낱말로 본다. 짧은 낱말은 엉뚱하게 바뀌기 쉬워 엄격하게 본다"""
    return 0.5 if len(sound) <= 5 else len(sound) * 0.25


# 받아쓰기가 이 앱의 이름을 잘못 적는 모양
OWN = {"덕배": ["덕대", "덕베", "떡배", "덕때"]}


def fix(text: str, words: dict[str, list[str]]) -> str:
    """words: 바른 낱말 → 틀리게 적히는 모양들. 틀린 모양은 그대로 바꾸고, 그 밖에는 소리가 비슷한 어절의 앞부분을 바꾼다"""
    for right, wrongs in {**OWN, **words}.items():
        for wrong in wrongs:
            text = text.replace(wrong, right)
    known = [(w, jamo(w)) for w in words if len(w) >= 2]
    parts = re.split(r"(\s+)", text)
    for i, part in enumerate(parts):
        if not part.strip() or any(w in part for w, _ in known):
            continue
        best = None
        for word, sound in known:
            # 조사가 붙으므로 어절의 앞에서 낱말과 같은 글자 수만 견준다
            head = part[: len(word)]
            if len(head) < len(word):
                continue
            gap = distance(jamo(head), sound)
            if gap <= _limit(sound) and (best is None or gap < best[0]):
                best = (gap, word)
        if best:
            parts[i] = best[1] + part[len(best[1]) :]
    return "".join(parts)


WAKE = "덕배형"


def wake(text: str, limit: float = 1.5) -> str | None:
    """'덕배형'으로 시작하면 그 뒤의 말(없으면 빈 글), 부른 것이 아니면 None"""
    said = text.strip().lstrip(",. ")
    compact = said.replace(" ", "")[:3].rstrip(",.!?")
    if len(compact) == 3 and distance(jamo(compact), jamo(WAKE)) <= limit:
        # 띄어 적혔어도 세 글자만큼 건너뛴다
        count = 0
        for i, ch in enumerate(said):
            count += not ch.isspace()
            if count == 3:
                return said[i + 1 :].lstrip(" ,.!?")
    return None
