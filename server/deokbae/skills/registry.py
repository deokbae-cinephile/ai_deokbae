import inspect
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any


@dataclass
class Answer:
    """기능을 쓴 결과. say가 있으면 그대로 답하고, 없으면 data를 모델에게 주어 답을 쓰게 한다"""

    say: str = ""
    data: str = ""
    cards: list[dict[str, Any]] = field(default_factory=list)


class SkillError(ValueError):
    """사용자에게 그대로 말해도 되는 오류"""


@dataclass
class Skill:
    call: Callable
    spec: dict[str, Any]
    params: dict[str, str]


SKILLS: dict[str, Skill] = {}


def skill(description: str, required: tuple[str, ...] = (), **params: str):
    """모델이 부를 수 있는 기능으로 등록한다. params는 인자 이름 → 설명"""

    def add(fn: Callable) -> Callable:
        spec = {
            "type": "function",
            "function": {
                "name": fn.__name__,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": {k: {"type": "string", "description": v} for k, v in params.items()},
                    "required": list(required),
                },
            },
        }
        SKILLS[fn.__name__] = Skill(fn, spec, params)
        return fn

    return add


def specs() -> list[dict[str, Any]]:
    return [s.spec for s in SKILLS.values()]


async def run(name: str, args: object) -> Answer:
    found = SKILLS.get(name)
    if not found or not isinstance(args, dict):
        raise SkillError("그 일은 아직 할 줄 몰라요.")
    # 모델이 지어낸 인자는 버리고, 숫자로 보낸 값도 글로 맞춘다
    clean = {k: str(v).strip() for k, v in args.items() if k in found.params and v is not None}
    missing = [k for k in found.spec["function"]["parameters"]["required"] if not clean.get(k)]
    if missing:
        raise SkillError("조금 더 자세히 말해 주세요.")
    result = found.call(**clean)
    return await result if inspect.isawaitable(result) else result


def day(value: str, name: str = "날짜") -> date:
    try:
        return date.fromisoformat(value[:10])
    except ValueError as e:
        raise SkillError(f"{name}를 알아듣지 못했어요. 다시 말해 주세요.") from e


def clock(value: str) -> str:
    """'9:5' 같은 값을 HH:MM으로. 비었으면 빈 글"""
    if not value:
        return ""
    m = re.fullmatch(r"(\d{1,2}):(\d{1,2})(?::\d+)?", value.strip())
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise SkillError("시각을 알아듣지 못했어요. 다시 말해 주세요.")
    return f"{int(m[1]):02}:{int(m[2]):02}"


def at(day_: date, time_: str) -> datetime:
    return datetime.fromisoformat(f"{day_.isoformat()}T{time_ or '00:00'}")


def josa(word: str, with_final: str, without: str) -> str:
    """받침에 맞는 조사를 붙인다: josa('우유', '을', '를') → '우유를'"""
    last = ord(word[-1]) - 0xAC00 if word else 0
    if 0 <= last < 11172:
        return word + (with_final if last % 28 else without)
    # 숫자·영어 등은 읽는 소리를 알 수 없어 둘 다 적지 않고 받침 없는 쪽으로 둔다
    return word + without
