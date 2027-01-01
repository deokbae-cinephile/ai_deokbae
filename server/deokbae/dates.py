"""날짜 계산: 음력, 되풀이. 모델에 맡기지 않는다"""

import calendar
from collections.abc import Iterator
from datetime import date, timedelta

from korean_lunar_calendar import KoreanLunarCalendar

REPEATS = ("매일", "평일", "매주", "매월", "매년")
WEEKDAYS = "월화수목금토일"


def lunar_to_solar(year: int, month: int, day: int) -> date | None:
    """음력(윤달 아님)을 양력으로. 그해 그달에 30일이 없으면 마지막 날(29일)로 본다"""
    lunar = KoreanLunarCalendar()
    for d in (day, 29) if day == 30 else (day,):
        # 그달에 없는 날이면 False를 돌려준다
        if lunar.setLunarDate(year, month, d, False):
            return date.fromisoformat(lunar.SolarIsoFormat())
    return None


def _clamped(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def anniversary(month: int, day: int, lunar: bool, start: date, end: date) -> Iterator[date]:
    """기간 안의 기념일. 양력 2월 29일은 평년에 2월 28일로 본다"""
    # 음력 동짓달·섣달은 양력으로 이듬해가 되므로 한 해 앞부터 본다
    for year in range(start.year - 1, end.year + 1):
        found = lunar_to_solar(year, month, day) if lunar else _clamped(year, month, day)
        if found and start <= found <= end:
            yield found


def repeated(first: date, repeat: str, start: date, end: date) -> Iterator[date]:
    """첫날부터 되풀이하는 일정이 기간 안에 오는 날들"""
    if not repeat:
        if start <= first <= end:
            yield first
        return
    if repeat in ("매월", "매년"):
        for year in range(max(first.year, start.year), end.year + 1):
            for month in range(1, 13) if repeat == "매월" else (first.month,):
                found = _clamped(year, month, first.day)
                if max(first, start) <= found <= end:
                    yield found
        return
    day = max(first, start)
    if repeat == "매주":
        day += timedelta(days=(first - day).days % 7)
    while day <= end:
        if repeat != "평일" or day.weekday() < 5:
            yield day
        day += timedelta(days=7 if repeat == "매주" else 1)


def tide(day: date, lat: float | None, lon: float | None) -> str:
    """물때. 음력 날짜로 센다: 서해는 7물때식, 남해·제주는 8물때식. 동해는 물때를 거의 타지 않아 비운다"""
    if lat is None or lon is None or (lon > 129.2 and lat > 35.3):
        return ""
    lunar = KoreanLunarCalendar()
    lunar.setSolarDate(day.year, day.month, day.day)
    south = lat < 35.0
    n = (lunar.lunarDay + (6 if south else 5)) % 15 + 1
    if south:
        return {15: "조금"}.get(n, f"{n}물")
    return {14: "조금", 15: "무시"}.get(n, f"{n}물")


def spoken(day: date, today: date) -> str:
    """'내일', '1월 8일 금요일'처럼 읽기 좋은 날짜"""
    near = {0: "오늘", 1: "내일", 2: "모레"}.get((day - today).days)
    if near:
        return near
    year = f"{day.year}년 " if day.year != today.year and abs((day - today).days) > 180 else ""
    return f"{year}{day.month}월 {day.day}일 {WEEKDAYS[day.weekday()]}요일"


def left(day: date, today: date) -> str:
    n = (day - today).days
    return "오늘" if n == 0 else f"{n}일 뒤" if n > 0 else f"{-n}일 전"


def spoken_time(value: str) -> str:
    """'14:30' → '오후 2시 30분'"""
    if not value:
        return ""
    hour, minute = (int(x) for x in value.split(":"))
    half = "오전" if hour < 12 else "오후"
    return f"{half} {hour % 12 or 12}시" + (f" {minute}분" if minute else "")
