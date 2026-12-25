"""덕배가 할 수 있는 일. 모델은 여기 등록된 것만 고를 수 있고, 계산과 저장은 코드가 한다"""

from . import dev, docs, health, memory, money, places, reminders, schedule, todos, trips, weather, web  # noqa: F401
from .registry import SKILLS, Answer, SkillError, run, specs

__all__ = ["SKILLS", "Answer", "SkillError", "run", "specs"]
