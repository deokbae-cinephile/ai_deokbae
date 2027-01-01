"""짧은 알림: 정한 시각에 푸시를 보낸다"""

from datetime import date, datetime, timedelta

from .. import dates, store
from .registry import Answer, SkillError, at, clock, day, josa, skill

LIMIT = 200


def pending() -> list[dict]:
    with store.db() as con:
        return [dict(r) for r in con.execute("select * from reminders where done = 0 order by at")]


def add(text: str, when: datetime, repeat: str = "") -> int:
    if len(pending()) >= LIMIT:
        raise SkillError("알림이 너무 많아. 먼저 정리해 줘.")
    with store.db() as con:
        cur = con.execute(
            "insert into reminders (text, at, repeat, first) values (?, ?, ?, ?)",
            (text[:200], when.isoformat(timespec="minutes"), repeat, when.date().isoformat()),
        )
        return int(cur.lastrowid or 0)


def remove(reminder_id: int) -> bool:
    with store.db() as con:
        return con.execute("delete from reminders where id = ?", (reminder_id,)).rowcount > 0


def snooze(reminder_id: int, minutes: int = 10) -> bool:
    """잠시 뒤 한 번 더. 되풀이 알림은 원래 차례를 그대로 두고 한 번짜리를 더한다"""
    with store.db() as con:
        row = con.execute("select * from reminders where id = ?", (reminder_id,)).fetchone()
        if not row:
            return False
        when = (store.now() + timedelta(minutes=minutes)).isoformat(timespec="minutes")
        if row["repeat"]:
            con.execute("insert into reminders (text, at) values (?, ?)", (row["text"], when))
        else:
            con.execute("update reminders set at = ?, done = 0 where id = ?", (when, reminder_id))
        return True


def advance(row: dict) -> None:
    """보낸 알림을 끝내거나 다음 차례로 넘긴다. 보내는 사이에 다시 예약했으면 새 예약을 둔다"""
    with store.db() as con:
        now = con.execute("select at, done from reminders where id = ?", (row["id"],)).fetchone()
        if not now or now["done"] or now["at"] != row["at"]:
            return
        if not row["repeat"]:
            con.execute("update reminders set done = 1 where id = ?", (row["id"],))
            return
        was, today = datetime.fromisoformat(row["at"]), store.now()
        # 31일에 시작한 매월 알림이 2월을 지나며 28일로 굳지 않게, 처음 날짜를 기준으로 센다
        first = date.fromisoformat(row["first"]) if row["first"] else was.date()
        following = next(
            (
                d
                for d in dates.repeated(first, row["repeat"], was.date(), today.date() + timedelta(days=400))
                if datetime.combine(d, was.time()) > max(was, today)
            ),
            None,
        )
        if following:
            con.execute(
                "update reminders set at = ? where id = ?",
                (datetime.combine(following, was.time()).isoformat(timespec="minutes"), row["id"]),
            )
        else:
            con.execute("update reminders set done = 1 where id = ?", (row["id"],))


def card(items: list[dict], title: str = "알림") -> dict:
    today = store.now().date()
    shown = []
    for r in items[:30]:
        when = datetime.fromisoformat(r["at"])
        shown.append({**r, "when": f"{dates.spoken(when.date(), today)} {dates.spoken_time(when.strftime('%H:%M'))}"})
    return {"kind": "reminders", "title": title, "items": shown}


@skill(
    "정해진 시각이나 몇 분 뒤에 알려 준다. '30분 뒤에', '저녁 7시에 ~하라고 해 줘'에 쓴다",
    ("text",),
    text="알릴 내용(짧게, 예: 빨래 꺼내기)",
    after_minutes="지금부터 몇 분 뒤인지 숫자",
    time="시각 HH:MM",
    date="날짜 YYYY-MM-DD(오늘이면 비움)",
    repeat="되풀이: 매일·평일·매주·매월·매년 중 하나(없으면 비움)",
)
def remind(text: str, after_minutes: str = "", time: str = "", date: str = "", repeat: str = "") -> Answer:
    now = store.now()
    repeat = repeat if repeat in dates.REPEATS else ""
    if after_minutes:
        try:
            minutes = float(after_minutes)
        except ValueError as e:
            raise SkillError("몇 분 뒤인지 다시 말해 줘.") from e
        if not 0 < minutes <= 60 * 24 * 366:
            raise SkillError("몇 분 뒤인지 다시 말해 줘.")
        when = now + timedelta(minutes=minutes)
    elif time:
        t = clock(time)
        when = at(day(date) if date else now.date(), t)
        if not date and when <= now:
            when += timedelta(days=1)
        # 되풀이는 조건에 맞는 첫날로 옮긴다 (토요일에 '평일마다'라고 하면 월요일부터)
        if repeat == "평일":
            while when.weekday() > 4:
                when += timedelta(days=1)
    else:
        raise SkillError("언제 알려 줄지 말해 줘.")
    if when <= now:
        raise SkillError("이미 지난 시각이야. 다시 말해 줘.")
    # 1분 안에 알릴 일이 분 단위로 잘려 바로 울리지 않게 올린다
    when = (when + timedelta(seconds=59)).replace(second=0, microsecond=0)
    new = add(text, when, repeat)
    shown = card([r for r in pending() if r["id"] == new], "알림 예약")
    return Answer(say=f"{shown['items'][0]['when']}에 {repeat + ' ' if repeat else ''}알려 줄게.", cards=[shown])


@skill("예약한 알림을 보여 준다")
def list_reminders() -> Answer:
    items = pending()
    if not items:
        return Answer(say="예약한 알림이 없어.")
    shown = card(items)
    return Answer(
        say=f"알림이 {len(items)}건 있어. 가장 가까운 것은 {shown['items'][0]['when']}, {josa(items[0]['text'], '이야', '야')}.",
        cards=[shown],
    )
