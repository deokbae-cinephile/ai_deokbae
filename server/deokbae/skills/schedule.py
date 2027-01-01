"""일정과 기념일. 원본은 vault/02_Areas/일정/일정.md"""

import calendar
import re
from datetime import date, timedelta

from .. import dates, store, vault
from .registry import Answer, SkillError, clock, day, josa, skill

EVENT = ["이름", "날짜", "시각", "되풀이", "장소", "메모"]
YEARLY = ["이름", "날짜", "달력", "메모"]


def _start() -> list[str]:
    return [*vault.header("Area", "개인/일정"), "# 일정"]


def _month_day(value: str, lunar: bool = False) -> tuple[int, int] | None:
    """달력에 있는 월·일만 받는다. 양력 2월 29일과 음력 30일은 그해에 없으면 말일로 본다"""
    m = re.fullmatch(r"(?:\d{4}-)?(\d{1,2})-(\d{1,2})", value.strip())
    if not m or not (1 <= int(m[1]) <= 12 and 1 <= int(m[2]) <= (30 if lunar else calendar.monthrange(2024, int(m[1]))[1])):
        return None
    return int(m[1]), int(m[2])


def between(start: date, end: date) -> tuple[list[dict], list[int]]:
    """기간 안의 일정·기념일을 날짜순으로, 그리고 읽지 못한 줄 번호(1부터)"""
    lines, found, bad = vault.read(vault.area("일정")), [], []
    for i, row in vault.table(lines, "기념일"):
        kind = row.get("달력") or "양력"
        md = _month_day(row.get("날짜", ""), kind == "음력")
        if not md or not row.get("이름") or kind not in ("양력", "음력"):
            bad.append(i + 1)
            continue
        for d in dates.anniversary(*md, kind == "음력", start, end):
            found.append(
                {
                    "name": row["이름"],
                    "date": d,
                    "time": "",
                    "memo": row.get("메모", ""),
                    "yearly": True,
                    "lunar": kind == "음력",
                    "repeat": "매년",
                    "place": "",
                    "line": lines[i],
                    "origin": f"{kind} {md[0]}월 {md[1]}일",
                }
            )
    for i, row in vault.table(lines, "일정"):
        first, repeat = vault.parse_date(row.get("날짜", "")), row.get("되풀이", "")
        try:
            time = clock(row.get("시각", ""))
        except SkillError:
            first, time = None, ""
        if not first or not row.get("이름") or repeat and repeat not in dates.REPEATS:
            bad.append(i + 1)
            continue
        for d in dates.repeated(first, repeat, start, end):
            found.append(
                {
                    "name": row["이름"],
                    "date": d,
                    "time": time,
                    "memo": row.get("메모", ""),
                    "yearly": False,
                    "lunar": False,
                    "repeat": repeat,
                    "place": row.get("장소", ""),
                    "line": lines[i],
                    "origin": "",
                }
            )
    return sorted(found, key=lambda e: (e["date"], e["time"], e["name"])), bad


def view(event: dict, today: date) -> dict:
    """화면에 보일 모양"""
    return {
        **event,
        "date": event["date"].isoformat(),
        "when": dates.spoken(event["date"], today),
        "left": dates.left(event["date"], today),
    }


def card(events: list[dict], title: str) -> dict:
    today = store.now().date()
    return {"kind": "schedule", "title": title, "items": [view(e, today) for e in events[:30]]}


def line(event: dict, today: date) -> str:
    when = f"{dates.spoken(event['date'], today)} {dates.spoken_time(event['time'])}".strip()
    return f"{when} {event['name']}"


@skill(
    "일정과 기념일(생일 포함)을 기간으로 찾는다. 특정 기념일이 언제인지 물으면 name을 넣고 1년을 본다",
    ("start", "end"),
    start="시작 날짜 YYYY-MM-DD",
    end="끝 날짜 YYYY-MM-DD",
    name="찾을 이름의 일부(선택)",
)
def find_schedule(start: str, end: str, name: str = "") -> Answer:
    a, b, today = day(start), day(end), store.now().date()
    if b < a or (b - a).days > 800:
        raise SkillError("기간을 알아듣지 못했어. 다시 말해 줘.")
    events, _ = between(a, b)
    key = name.replace(" ", "")
    if key:
        events = [e for e in events if key in e["name"].replace(" ", "")]
    if not events:
        return Answer(say=f"{name} 일정은 찾지 못했어." if name else "그 기간에는 일정이 없어.")
    lines = [line(e, today) for e in events]
    many = f" 그리고 {len(lines) - 3}건이 더 있어." if len(lines) > 3 else ""
    if len(lines) > 1:
        said = f"{len(lines)}건 있어. {josa(', '.join(lines[:3]), '이야', '야')}.{many}"
    elif (events[0]["date"] - today).days in (0, 1, 2):
        said = f"{lines[0]} 있어."
    else:
        said = f"{lines[0]}, {josa(dates.left(events[0]['date'], today), '이야', '야')}."
    return Answer(say=said, cards=[card(events, "일정")])


def _confirm(action: str, args: dict, title: str, detail: str) -> Answer:
    """저장하기 전에 들은 내용을 보이고 확인을 받는다"""
    return Answer(
        say=f"{detail}, 맞으면 '응'이라고 해 줘.",
        cards=[{"kind": "confirm", "action": action, "args": args, "title": title, "detail": detail}],
    )


@skill(
    "한 번짜리 일정이나 되풀이 일정을 등록한다. 생일·기념일은 add_anniversary를 쓴다",
    ("name", "date"),
    name="일정 이름(날짜와 시각은 빼고)",
    date="첫 날짜 YYYY-MM-DD",
    time="시각 HH:MM(말하지 않았으면 비움)",
    repeat="되풀이: 매일·평일·매주·매월·매년 중 하나(없으면 비움)",
    place="가야 하는 장소(말했을 때만)",
    memo="덧붙인 말(선택)",
)
def add_event(name: str, date: str, time: str = "", repeat: str = "", place: str = "", memo: str = "") -> Answer:
    d, t = day(date), clock(time)
    if repeat and repeat not in dates.REPEATS:
        repeat = ""
    today = store.now().date()
    detail = " ".join(x for x in (repeat, dates.spoken(d, today), dates.spoken_time(t), vault.cell(name)) if x)
    if place:
        detail += f"({vault.cell(place)})"
    if d < today and not repeat:
        detail += "(지난 날짜야)"
    return _confirm(
        "event",
        {
            "name": vault.cell(name),
            "date": d.isoformat(),
            "time": t,
            "repeat": repeat,
            "place": vault.cell(place),
            "memo": vault.cell(memo),
        },
        "일정 등록",
        detail,
    )


@skill(
    "해마다 오는 생일이나 기념일을 등록한다",
    ("name", "month_day"),
    name="기념일 이름(예: 어머니 생신)",
    month_day="월-일 MM-DD",
    calendar="양력 또는 음력(말하지 않았으면 양력)",
    memo="덧붙인 말(선택)",
)
def add_anniversary(name: str, month_day: str, calendar: str = "양력", memo: str = "") -> Answer:
    kind = "음력" if "음" in calendar else "양력"
    md = _month_day(month_day, kind == "음력")
    if not md:
        raise SkillError("날짜를 알아듣지 못했어. 몇 월 며칠인지 다시 말해 줘.")
    today = store.now().date()
    upcoming = next(iter(sorted(dates.anniversary(*md, kind == "음력", today, today + timedelta(days=400)))), None)
    if not upcoming:
        raise SkillError("그런 날짜는 없어. 다시 말해 줘.")
    detail = f"{vault.cell(name)}, 해마다 {kind} {md[0]}월 {md[1]}일"
    if kind == "음력":
        detail += f"(다음은 {dates.spoken(upcoming, today)})"
    return _confirm(
        "anniversary",
        {"name": vault.cell(name), "month_day": f"{md[0]:02}-{md[1]:02}", "calendar": kind, "memo": vault.cell(memo)},
        "기념일 등록",
        detail,
    )


def save(action: str, args: dict) -> str:
    """확인받은 내용을 저장한다. 화면이 보낸 값이므로 다시 확인한다"""
    name = vault.cell(args.get("name"))[:60]
    memo = vault.cell(args.get("memo"))[:200]
    if not name:
        raise SkillError("이름이 비어 있어.")
    if action == "event":
        repeat = str(args.get("repeat") or "")
        if repeat and repeat not in dates.REPEATS:
            raise SkillError("되풀이를 알아듣지 못했어.")
        values = [
            name,
            day(str(args.get("date") or "")).isoformat(),
            clock(str(args.get("time") or "")),
            repeat,
            vault.cell(args.get("place"))[:60],
            memo,
        ]
        vault.add_row(vault.area("일정"), "일정", EVENT, values, _start())
    elif action == "anniversary":
        kind = args.get("calendar")
        md = _month_day(str(args.get("month_day") or ""), kind == "음력")
        if not md or kind not in ("양력", "음력"):
            raise SkillError("날짜를 알아듣지 못했어.")
        vault.add_row(vault.area("일정"), "기념일", YEARLY, [name, f"{md[0]:02}-{md[1]:02}", kind, memo], _start())
    else:
        raise SkillError("알 수 없는 요청이야.")
    return name


def remove(line_: str) -> bool:
    return line_.lstrip().startswith("|") and vault.replace_line(vault.area("일정"), line_, None)


@skill("등록한 일정이나 기념일을 지운다", ("name",), name="지울 일정 이름의 일부")
def remove_schedule(name: str) -> Answer:
    today = store.now().date()
    events, _ = between(today - timedelta(days=31), today + timedelta(days=400))
    found = {e["line"]: e for e in events if name.replace(" ", "") in e["name"].replace(" ", "")}
    if not found:
        return Answer(say=f"{name} 일정은 찾지 못했어.")
    if len(found) > 1:
        return Answer(
            say="여러 개가 있어. 화면에서 지울 것을 골라 줘.", cards=[{**card(list(found.values()), "지울 일정"), "removable": True}]
        )
    event = next(iter(found.values()))
    return Answer(
        say=f"{line(event, today)}, 지우려면 '응'이라고 해 줘.",
        cards=[
            {"kind": "confirm", "action": "remove", "args": {"line": event["line"]}, "title": "일정 지우기", "detail": line(event, today)}
        ],
    )
