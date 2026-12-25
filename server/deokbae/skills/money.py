"""가계부. 원본은 vault/02_Areas/가계부/YYYY-MM.md, 합계는 코드가 계산한다"""

import re
from collections import Counter

from .. import store, vault
from .registry import Answer, SkillError, day, josa, skill

NAMES = ["날짜", "내용", "분류", "금액"]
KINDS = ("식비", "카페", "교통", "생필품", "의류", "건강", "낚시", "취미", "선물", "주거", "통신", "기타")


def won(value: str) -> int:
    """'9,000원', '1만 2천원', '3.5만' → 원"""
    text = re.sub(r"[\s,원]", "", value)
    sign = -1 if text.startswith("-") else 1
    text = text.lstrip("-")
    if re.fullmatch(r"\d+", text):
        return sign * int(text)
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)만)?(?:(\d+)천)?(?:(\d+)백)?(\d+)?", text)
    if not text or not m:
        raise SkillError("금액을 알아듣지 못했어요. 다시 말해 주세요.")
    return sign * round(float(m[1] or 0) * 10000 + int(m[2] or 0) * 1000 + int(m[3] or 0) * 100 + int(m[4] or 0))


def entries(month: str) -> list[dict]:
    found = []
    lines = vault.read(vault.monthly("가계부", month))
    for i, row in vault.table(lines):
        try:
            found.append(
                {
                    "date": day(row.get("날짜", "")).isoformat(),
                    "name": row.get("내용", ""),
                    "group": row.get("분류") or "기타",
                    "amount": won(row.get("금액", "")),
                    "line": lines[i],
                }
            )
        except SkillError:
            continue
    return found


def card(month: str, items: list[dict], title: str) -> dict:
    return {
        "kind": "money",
        "title": title,
        "month": month,
        "total": sum(e["amount"] for e in items),
        "groups": [
            {"name": k, "amount": v}
            for k, v in Counter({g: sum(e["amount"] for e in items if e["group"] == g) for g in {e["group"] for e in items}}).most_common()
        ],
        "items": items[-30:],
    }


@skill(
    "쓴 돈을 가계부에 적는다. '점심 9천 원', '택시비 만이천 원'에 쓴다",
    ("name", "amount"),
    name="무엇에 썼는지",
    amount="금액(숫자, 원 단위. 돌려받은 돈은 음수)",
    group=f"분류: {'·'.join(KINDS)} 중 하나",
    date="날짜 YYYY-MM-DD(오늘이면 비움)",
)
def add_expense(name: str, amount: str, group: str = "기타", date: str = "") -> Answer:
    value, on = won(amount), day(date) if date else store.now().date()
    if not value or abs(value) > 1_000_000_000:
        raise SkillError("금액을 알아듣지 못했어요. 다시 말해 주세요.")
    group = group if group in KINDS else "기타"
    month = on.isoformat()[:7]
    vault.add_row(
        vault.monthly("가계부", month),
        "",
        NAMES,
        [on.isoformat(), name, group, value],
        [*vault.header("Area", "개인/가계부"), f"# {month} 가계부", ""],
    )
    items = entries(month)
    total = sum(e["amount"] for e in items if e["group"] == group)
    return Answer(
        say=f"{name} {value:,}원 적었어요. 이번 달 {josa(group, '은', '는')} {total:,}원이에요."
        if month == store.stamp()[:7]
        else f"{name} {value:,}원 적었어요.",
        cards=[card(month, items, f"{int(month[5:])}월 가계부")],
    )


@skill("가계부의 합계와 내역을 본다", (), month="달 YYYY-MM(이번 달이면 비움)", group=f"분류: {'·'.join(KINDS)} 중 하나(전체면 비움)")
def sum_expenses(month: str = "", group: str = "") -> Answer:
    month = month[:7] or store.stamp()[:7]
    day(f"{month}-01", "달")
    items = [e for e in entries(month) if not group or e["group"] == group]
    label = "이번 달" if month == store.stamp()[:7] else f"{int(month[5:])}월"
    if not items:
        return Answer(say=f"{label} {group + ' ' if group else ''}기록이 없어요.")
    total = sum(e["amount"] for e in items)
    return Answer(
        say=f"{label} {josa(group or '지출', '은', '는')} {len(items)}건, 모두 {total:,}원이에요.",
        cards=[card(month, items, f"{label} {group or '가계부'}")],
    )


def remove(line: str) -> bool:
    m = re.match(r"\| (\d{4}-\d{2})-\d{2} \|", line)
    return bool(m) and vault.replace_line(vault.monthly("가계부", m[1]), line, None)
