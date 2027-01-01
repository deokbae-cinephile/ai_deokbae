"""때맞춰 하는 일: 일정·짧은 알림, 브리핑, 백업. 모델 없이 돈다"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, time, timedelta

from . import backup, briefing, dates, push, store
from .skills import reminders, schedule

log = logging.getLogger("deokbae.jobs")
TICK = 15
# 기념일·일정을 알리는 날(며칠 전)과 시각
AHEAD = (7, 1, 0)
AT = time(9, 0)
# 맥이 꺼져 있던 동안의 알림을 되살리는 기간. 더 오래된 것은 보내지 않는다
LATE = timedelta(hours=36)
# 이만큼 늦었으면 놓친 알림이라고 알린다
MISSED = timedelta(minutes=10)


def aheads(event: dict) -> tuple[int, ...]:
    """며칠 전에 알릴지. 날마다 되풀이하는 일은 며칠 전부터 알리면 끝없이 울리므로 당일만 알린다"""
    return (0,) if event["repeat"] in ("매일", "평일") else AHEAD[1:] if event["repeat"] == "매주" else AHEAD


def phone_keeps_time() -> bool:
    """휴대폰 앱이 알림을 미리 받아 두었는지. 그러면 맥은 같은 것을 보내지 않는다"""
    seen = store.settings()["phone_seen"]
    return bool(seen) and store.now() - datetime.fromisoformat(seen) < timedelta(days=7)


def was_sent(key: str) -> bool:
    with store.db() as con:
        return con.execute("select 1 from sent where key = ?", (key,)).fetchone() is not None


def mark(key: str) -> None:
    with store.db() as con:
        con.execute("insert or ignore into sent values (?, ?)", (key, store.stamp()))


async def _once(key: str, send: Callable[[], Awaitable[bool]]) -> None:
    """받은 기기가 있을 때만 보낸 것으로 적는다. 없으면 다음에 다시 보낸다"""
    if not was_sent(key) and await send():
        mark(key)


def _title(title: str, planned: datetime, now: datetime) -> str:
    return f"놓친 알림: {title}" if now - planned > MISSED else title


async def schedule_alerts(now: datetime) -> None:
    """7일 전, 전날, 당일 오전 9시"""
    today = now.date()
    # 지난 이틀 것도 본다: 꺼져 있던 동안 지나간 알림
    events, _ = schedule.between(today - timedelta(days=2), today + timedelta(days=max(AHEAD)))
    for event in events:
        due = [(n, at) for n in aheads(event) if (at := datetime.combine(event["date"] - timedelta(days=n), AT)) <= now <= at + LATE]
        if not due:
            continue
        # 전날 것을 놓치고 당일이 됐으면 겹쳐 울리지 않게 마지막 것만 보낸다
        ahead, planned = due[-1]
        # 같은 날 이름이 같은 일정도 시각이 다르면 따로 알린다
        key = f"event:{event['name']}:{event['date']}:{event['time']}:"
        when = f"{dates.spoken(event['date'], today)} {dates.spoken_time(event['time'])}".strip()
        body = when + (f" · {event['memo']}" if event["memo"] else "")
        if not was_sent(f"{key}{ahead}") and await push.send(_title(event["name"], planned, now), body, f"{key}{ahead}", "/?open=schedule"):
            for n, _ in due:
                mark(f"{key}{n}")


async def reminder_alerts(now: datetime) -> None:
    for row in reminders.pending():
        planned = datetime.fromisoformat(row["at"])
        if planned > now:
            break
        if phone_keeps_time():
            reminders.advance(row)
            continue
        actions = [{"action": "snooze", "title": "10분 뒤 다시"}, {"action": "done", "title": "완료"}]
        sent = await push.send(
            _title(row["text"], planned, now),
            dates.spoken_time(planned.strftime("%H:%M")),
            f"reminder:{row['id']}",
            "/?open=reminders",
            actions,
        )
        # 받을 기기가 없으면 하루까지 기다렸다가 넘긴다 (되풀이 알림이 영영 밀리지 않게)
        if sent or now - planned > timedelta(days=1):
            reminders.advance(row)


async def daily(now: datetime, name: str, at: str, make: Callable[[], Awaitable[dict]]) -> None:
    """하루 한 번. 시각을 비우면 보내지 않고, 세 시간 넘게 늦으면 그날은 건너뛴다"""
    if not at:
        return
    planned = datetime.combine(now.date(), time.fromisoformat(at))
    key = f"{name}:{now.date()}"
    if not planned <= now <= planned + timedelta(hours=3) or was_sent(key) or not push.devices():
        return
    made = await make()
    if await push.send(made["title"], made["text"], key, f"/?open={name}"):
        mark(key)
        store.add_message("assistant", made["text"], cards=made["cards"])


async def nightly_backup(now: datetime) -> None:
    """새벽 4시부터 하루 한 번. 매달 첫 백업은 풀어 보고, 문제가 있으면 알린다"""
    key = f"backup:{now.date()}"
    # 실패하면 한 시간 뒤에 다시 한다
    failed = f"backup-failed:{now:%Y-%m-%d %H}"
    if now.hour < 4 or was_sent(key) or was_sent(failed):
        return
    try:
        path = await asyncio.to_thread(backup.make)
        month = f"backup-check:{now:%Y-%m}"
        if not was_sent(month):
            await asyncio.to_thread(backup.check, path)
            mark(month)
        mark(key)
    except (backup.BackupError, OSError) as e:
        reason = str(e)[:200]
        log.error("백업 실패: %s", reason)
        mark(failed)
        await _once(f"backup-told:{now.date()}", lambda: push.send("백업을 하지 못했어", reason, "backup"))


async def tick() -> None:
    now, settings = store.now(), store.settings()
    for job in (
        lambda: reminder_alerts(now),
        lambda: schedule_alerts(now),
        lambda: daily(now, "briefing", settings["briefing"], briefing.morning),
        lambda: daily(now, "evening", settings["evening"], briefing.evening),
        lambda: nightly_backup(now),
    ):
        try:
            await job()
        except Exception:  # 하나가 실패해도 나머지 알림은 보낸다
            log.exception("때맞춰 하는 일 실패")


async def loop() -> None:
    while True:
        await tick()
        await asyncio.sleep(TICK)
