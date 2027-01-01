"""나가기 전 알림. 장소가 적힌 일정에 늦지 않게 나갈 때를 알린다. 걸리는 시간은 거리로 어림한 값이라 그렇다고 밝힌다"""

from datetime import date, datetime, time, timedelta

from . import store
from .skills import SkillError, places, weather

SPARE = 10  # 챙기고 나서는 시간(분)
NEAR = 700  # 이보다 가까우면 알리지 않는다(m)
RECENT = timedelta(hours=6)
KEEP = timedelta(days=60)


def minutes(meters: int) -> int:
    """차로 걸리는 시간(분). 길은 직선보다 1.35배 길고, 멀수록 빨리 간다고 본다"""
    km = meters * 1.35 / 1000
    speed = 18 if km < 5 else 25 if km < 20 else 45 if km < 60 else 75
    return max(5, round(km / speed * 60 / 5) * 5)


async def _spot(place: str) -> dict | None:
    """장소의 좌표. 한 번 찾은 곳은 다시 묻지 않는다"""
    saved = store.cached(f"place:{place}")
    if saved and store.now() - datetime.fromisoformat(saved[1]) < KEEP:
        return saved[0]
    try:
        found = await places.where(place)
    except SkillError:
        return None
    spot = {k: found[k] for k in ("name", "lat", "lon")}
    store.cache(f"place:{place}", spot)
    return spot


def _start(at: datetime, now: datetime) -> tuple[float, float] | None:
    """곧 있을 일은 지금 있는 곳에서, 먼 일은 기본 지역에서 나선다고 본다"""
    s = store.settings()
    if s["here"] and s["here_at"] and now - datetime.fromisoformat(s["here_at"]) < RECENT and at - now < RECENT:
        return s["here"][0], s["here"][1]
    if s["lat"] is not None:
        return s["lat"], s["lon"]
    spot = weather.spot()
    return (spot["lat"], spot["lon"]) if spot else None


async def alarms(events: list[dict], now: datetime, until: datetime) -> list[dict]:
    if not store.settings()["leave"]:
        return []
    found = []
    for event in events:
        if not event.get("place") or not event["time"]:
            continue
        day: date = event["date"]
        at = datetime.combine(day, time.fromisoformat(event["time"]))
        start = _start(at, now)
        if not now < at <= until or not start:
            continue
        spot = event.get("spot") or await _spot(event["place"])
        if not spot or (meters := places.distance(start, (spot["lat"], spot["lon"]))) < NEAR:
            continue
        long = minutes(meters)
        ring = at - timedelta(minutes=long + SPARE)
        if ring <= now:
            continue
        spent = f"{long // 60}시간 {long % 60}분".replace(" 0분", "") if long >= 60 else f"{long}분"
        found.append(
            {
                "id": f"leave:{event['name']}:{day}:{event['time']}",
                "at": ring,
                "kind": "leave",
                "title": f"{event['name']}, {SPARE}분 안에 나가면 돼",
                "body": f"{event['place']}까지 차로 {spent}쯤 걸려(거리로 어림한 시간).",
                "open": places.app_link(spot),
            }
        )
    return found
