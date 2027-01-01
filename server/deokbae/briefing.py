"""아침 브리핑과 저녁 정리. 내용은 코드가 모으고, 모델이 꺼져 있어도 나간다"""

from datetime import date, timedelta

from . import dates, store
from .skills import SkillError, schedule, todos, trips, weather
from .skills.registry import josa


async def _weather(on: date) -> tuple[str, list[dict], str]:
    """(문장, 카드, 빠진 것)"""
    place = (weather.spot() or {}).get("place", "")
    try:
        found = await weather.home(on)
    except SkillError:
        return "", [], "날씨"
    if not found:
        return "", [], ""
    return weather.sentence(found[0], place, store.now().date()), [weather.card(found[0], place, found[1])], ""


async def _trips(on: date) -> tuple[list[dict], str]:
    try:
        found, _ = await trips.upcoming()
    except SkillError:
        return [], "출조 일정"
    return [t for t in found if t["date"] == on.isoformat()], ""


def _listed(items: list[str]) -> str:
    return josa(", ".join(items), "이", "가")


async def morning() -> dict:
    """날씨 → 오늘 일정과 출조 → 오늘까지 할 일 → 7일 안의 기념일"""
    today = store.now().date()
    said, cards, gone = await _weather(today)
    parts, missing = [said] if said else [], [gone] if gone else []

    events, _ = schedule.between(today, today)
    fishing, gone = await _trips(today)
    if gone:
        missing.append(gone)
    names = [f"{dates.spoken_time(e['time'])} {e['name']}".strip() for e in events]
    names += [f"{dates.spoken_time(t['time'])} {t['place'] or t['name']} 출조".strip() for t in fishing]
    parts.append(f"오늘은 {_listed(names)} 있어." if names else "오늘 일정은 없어.")
    if events:
        cards.append(schedule.card(events, "오늘 일정"))
    if fishing:
        cards.append({"kind": "trips", "title": "오늘 출조", "items": fishing, "at": store.stamp()})

    due = [t for t in todos.open_items() if t["due"] and t["due"] <= today.isoformat()]
    if due:
        parts.append(f"오늘까지 할 일은 {_listed([t['text'] for t in due])} 있어.")
        cards.append({"kind": "todos", "title": "오늘까지 할 일", "items": due})

    soon = [e for e in schedule.between(today + timedelta(days=1), today + timedelta(days=7))[0] if e["yearly"]]
    if soon:
        parts.append(f"{', '.join(schedule.line(e, today) for e in soon)}도 다가와.")
        cards.append(schedule.card(soon, "다가오는 기념일"))
    if missing:
        parts.append(f"{josa(', '.join(missing), '은', '는')} 받지 못해 뺐어.")
    return {"title": "아침 브리핑", "text": " ".join(parts), "cards": cards}


async def evening() -> dict:
    """오늘 끝낸 일 → 못 끝낸 일 → 내일 일정과 날씨"""
    today = store.now().date()
    tomorrow = today + timedelta(days=1)
    everything = todos.everything()
    done = [t["text"] for t in everything if t["done_on"] == today.isoformat()]
    left = [t for t in everything if not t["done"] and t["due"] and t["due"] <= today.isoformat()]
    parts, cards, missing = [], [], []
    if done:
        parts.append(f"오늘 {len(done)}가지를 끝냈어.")
    if left:
        parts.append(f"{_listed([t['text'] for t in left])} 남았어. 내일로 미룰 수 있어.")
        cards.append({"kind": "todos", "title": "못 끝낸 일", "items": left, "postpone": tomorrow.isoformat()})
    events, _ = schedule.between(tomorrow, tomorrow)
    fishing, gone = await _trips(tomorrow)
    if gone:
        missing.append(gone)
    names = [f"{dates.spoken_time(e['time'])} {e['name']}".strip() for e in events]
    names += [f"{dates.spoken_time(t['time'])} {t['place'] or t['name']} 출조".strip() for t in fishing]
    parts.append(f"내일은 {_listed(names)} 있어." if names else "내일 일정은 없어.")
    if events:
        cards.append(schedule.card(events, "내일 일정"))
    # 일정에 적어 둔 준비물
    parts += [f"{e['name']}에는 {josa(e['memo'], '을', '를')} 챙겨." for e in events if e["memo"]]
    if fishing:
        cards.append({"kind": "trips", "title": "내일 출조", "items": fishing, "at": store.stamp()})
    said, shown, gone = await _weather(tomorrow)
    if said:
        parts.append(said)
        cards += shown
    if gone:
        missing.append(gone)
    if missing:
        parts.append(f"{josa(', '.join(missing), '은', '는')} 받지 못해 뺐어.")
    return {"title": "저녁 정리", "text": " ".join(parts), "cards": cards}


WINDY, HIGH = 10, 1.5  # 배가 뜨지 못할 수 있어 다시 확인하라고 할 바람(초속 m)과 파도(m)


async def fishing() -> dict:
    """내일 출조: 시각과 곳 → 물때 → 날씨·바람·파도 → 안 챙긴 장비"""
    today = store.now().date()
    tomorrow = today + timedelta(days=1)
    going, gone = await _trips(tomorrow)
    if not going:
        return {"title": "내일 출조", "text": "출조 일정을 받지 못했어." if gone else "내일은 출조가 없어.", "cards": []}
    parts, cards = [], [{"kind": "trips", "title": "내일 출조", "items": going, "at": store.stamp()}]
    for trip in going:
        parts.append(f"내일 {dates.spoken_time(trip['time'])} {trip['place'] or trip['name']} 출조야.".replace("  ", " "))
        if mul := dates.tide(tomorrow, trip["lat"], trip["lon"]):
            parts.append(f"물때는 {josa(mul, '이야', '야')}.")
        if trip["lat"] is not None:
            # 포인트의 정확한 좌표를 밖으로 보내지 않게 약 1km로 줄인다
            lat, lon = round(trip["lat"], 2), round(trip["lon"], 2)
            try:
                data, at = await weather.forecast(lat, lon)
                sky = weather.summary(data, tomorrow)
            except SkillError:
                sky, at = None, ""
            wave = await weather.waves(lat, lon, tomorrow)
            if sky:
                parts.append(f"{sky['sky']}, {sky['low']}도에서 {sky['high']}도고 바람은 초속 {sky['wind']}미터까지 불어.")
                cards.append(weather.card(sky, trip["place"] or "출조지", at))
            if wave is not None:
                parts.append(f"파도는 {wave:.1f}미터까지 일어.")
            if (sky and sky["wind"] >= WINDY) or (wave or 0) >= HIGH:
                parts.append("배가 뜨는지 한 번 더 확인해 봐.")
        if trip["gear"]:
            parts.append(f"아직 안 챙긴 것은 {josa(', '.join(trip['gear'][:8]), '이야', '야')}.")
            cards.append({"kind": "gear", "title": "안 챙긴 장비", "items": [{"name": g} for g in trip["gear"]]})
        if trip["memo"]:
            parts.append(f"적어 둔 것: {trip['memo'][:100]}.")
    return {"title": "내일 출조", "text": " ".join(parts), "cards": cards}
