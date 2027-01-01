"""건강 기록. 원본은 vault/02_Areas/건강/YYYY-MM.md. 적고 보여 주기만 하고 진단하지 않는다"""

import re
from datetime import timedelta

from .. import dates, store, vault
from .registry import Answer, day, skill

NAMES = ["날짜", "종류", "값", "메모"]


def entries(days: int = 31) -> list[dict]:
    today = store.now().date()
    start = today - timedelta(days=days)
    months, d = [], start.replace(day=1)
    while d <= today:
        months.append(d.isoformat()[:7])
        d = (d + timedelta(days=32)).replace(day=1)
    found = []
    for month in months:
        lines = vault.read(vault.monthly("건강", month))
        for i, row in vault.table(lines):
            on = vault.parse_date(row.get("날짜", ""))
            if on and start <= on <= today:
                found.append(
                    {
                        "date": on.isoformat(),
                        "name": row.get("종류", ""),
                        "value": row.get("값", ""),
                        "memo": row.get("메모", ""),
                        "line": lines[i],
                    }
                )
    return sorted(found, key=lambda e: e["date"])


def card(items: list[dict], title: str) -> dict:
    return {"kind": "health", "title": title, "items": items[-30:]}


@skill(
    "운동·몸무게·수면·혈압 같은 건강 기록을 적는다",
    ("name", "value"),
    name="종류(예: 걷기, 몸무게, 수면)",
    value="값과 단위(예: 30분, 72kg)",
    memo="덧붙인 말(선택)",
    date="날짜 YYYY-MM-DD(오늘이면 비움)",
)
def add_health(name: str, value: str, memo: str = "", date: str = "") -> Answer:
    on = day(date) if date else store.now().date()
    month = on.isoformat()[:7]
    vault.add_row(
        vault.monthly("건강", month),
        "",
        NAMES,
        [on.isoformat(), name, value, memo],
        [*vault.header("Area", "개인/건강"), f"# {month} 건강", ""],
    )
    return Answer(
        say=f"{dates.spoken(on, store.now().date())} {name} {value}, 적었어.",
        cards=[card([e for e in entries() if e["name"] == vault.cell(name)], f"{name} 기록")],
    )


@skill("건강 기록을 본다", (), name="종류(전체면 비움)", days="최근 며칠인지 숫자(기본 30)")
def show_health(name: str = "", days: str = "30") -> Answer:
    span = min(int(days), 366) if days.isdigit() and int(days) else 30
    items = [e for e in entries(span) if not name or name in e["name"]]
    if not items:
        return Answer(say=f"최근 {span}일 동안 {name + ' ' if name else ''}기록이 없어.")
    last = items[-1]
    say = f"최근 {span}일 동안 {len(items)}번 적었어. 마지막은 {dates.spoken(day(last['date']), store.now().date())} {last['name']} {last['value']}이야."
    minutes = [int(m[1]) for e in items if (m := re.fullmatch(r"(\d+)\s*분", e["value"]))]
    if name and len(minutes) == len(items) > 1:
        say += f" 모두 {sum(minutes)}분이야."
    return Answer(say=say, cards=[card(items, f"{name or '건강'} 기록")])


def remove(line: str) -> bool:
    m = re.match(r"\| (\d{4}-\d{2})-\d{2} \|", line)
    return bool(m) and vault.replace_line(vault.monthly("건강", m[1]), line, None)
