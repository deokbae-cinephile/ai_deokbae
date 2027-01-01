"""휴대폰에 미리 맡길 알림. 앱이 받아 두었다가 맥이 꺼져 있어도 제때 울린다"""

from datetime import date, datetime, time, timedelta

from . import dates, store
from .jobs import AT, aheads
from .skills import SkillError, reminders, schedule, todos, trips
from .skills.registry import josa

DAYS = 14
LIMIT = 200


async def _fishing() -> list[dict]:
    """출조도 일정처럼 알린다. 받지 못하면 뺀다"""
    try:
        found, _ = await trips.upcoming()
    except SkillError:
        return []
    return [
        {"name": f"{t['place'] or t['name']} 출조", "date": date.fromisoformat(t["date"]), "time": t["time"], "memo": "", "repeat": ""}
        for t in found
    ]


def _events(now: datetime, until: datetime, fishing: list[dict]) -> list[dict]:
    found = []
    events, _ = schedule.between(now.date(), until.date() + timedelta(days=7))
    for event in [*events, *fishing]:
        for ahead in aheads(event):
            at = datetime.combine(event["date"] - timedelta(days=ahead), AT)
            # 아침 일찍 있는 일은 9시에 알리면 늦으므로 한 시간 전에 알린다
            if ahead == 0 and event["time"] and event["time"] <= "10:00":
                at = datetime.combine(event["date"], time.fromisoformat(event["time"])) - timedelta(hours=1)
            if now < at <= until:
                when = f"{dates.spoken(event['date'], at.date())} {dates.spoken_time(event['time'])}".strip()
                body = when + (f" · {event['memo']}" if event["memo"] else "")
                key = f"event:{event['name']}:{event['date']}:{event['time']}:{ahead}"
                found.append({"id": key, "at": at, "kind": "schedule", "title": event["name"], "body": body})
    return found


def _reminders(now: datetime, until: datetime) -> list[dict]:
    found = []
    for row in reminders.pending():
        at = datetime.fromisoformat(row["at"])
        first = date.fromisoformat(row["first"]) if row["first"] else at.date()
        days = dates.repeated(first, row["repeat"], at.date(), until.date()) if row["repeat"] else [at.date()]
        for day in days:
            when = datetime.combine(day, at.time())
            if now < when <= until:
                found.append(
                    {"id": f"reminder:{row['id']}:{when:%Y%m%d%H%M}", "at": when, "kind": "reminder", "title": row["text"], "body": ""}
                )
    return found


def plain(day: date) -> str:
    """맥에서 새로 받지 못했을 때 읽을 그날의 일정과 할 일"""
    names = [f"{dates.spoken_time(e['time'])} {e['name']}".strip() for e in schedule.between(day, day)[0]]
    due = [t["text"] for t in todos.open_items() if t["due"] and t["due"] <= day.isoformat()]
    said = f"{josa(', '.join(names), '이', '가')} 있어." if names else "일정은 없어."
    return said + (f" 할 일은 {josa(', '.join(due), '이', '가')} 남았어." if due else "")


def _daily(now: datetime, until: datetime) -> list[dict]:
    settings, found = store.settings(), []
    for name, title, ahead in (("briefing", "아침 브리핑", 0), ("evening", "저녁 정리", 1)):
        if not settings[name]:
            continue
        for n in range(DAYS + 1):
            day = now.date() + timedelta(days=n)
            at = datetime.combine(day, time.fromisoformat(settings[name]))
            if now < at <= until:
                body = ("오늘 " if ahead == 0 else "내일 ") + plain(day + timedelta(days=ahead))
                found.append({"id": f"{name}:{day}", "at": at, "kind": name, "title": title, "body": body})
    return found


async def planned() -> list[dict]:
    """앞으로 두 주 동안 울릴 것. 시각은 이 맥의 시각(한국)"""
    now = store.now()
    until = now + timedelta(days=DAYS)
    found = sorted([*_events(now, until, await _fishing()), *_reminders(now, until), *_daily(now, until)], key=lambda a: a["at"])
    hidden = store.settings()["private_push"]
    return [{**a, "at": a["at"].isoformat(timespec="minutes"), "body": "앱에서 확인해 줘." if hidden else a["body"]} for a in found[:LIMIT]]
