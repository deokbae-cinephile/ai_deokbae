"""말로 한 부탁이 문서에 맞게 적히는지. 모델이 고른 도구와 인자는 정해 두고 그 뒤를 본다"""

from datetime import datetime, timedelta

import pytest

from deokbae import config, store, vault
from deokbae.skills import SkillError, money, reminders, run, schedule, todos


def text(name):
    return vault.area(name).read_text(encoding="utf-8")


async def test_음력_생신은_확인을_받은_뒤에만_저장한다(say, model):
    model.script.append(("add_anniversary", {"name": "어머니 생신", "month_day": "09-03", "calendar": "음력"}))
    said = await say("어머니 생신은 음력 9월 3일이야")
    assert "음력 9월 3일" in said.text and "2027년 10월 2일" in said.text and said.cards[0]["kind"] == "confirm"
    assert not vault.area("일정").exists()
    said = await say("응")
    assert "저장했어요" in said.text and "| 어머니 생신 | 09-03 | 음력 |  |" in text("일정")
    assert said.cards[0]["items"][0]["date"] == "2027-10-02"


async def test_아니라고_하면_저장하지_않는다(say, model):
    model.script.append(("add_event", {"name": "치과", "date": "2026-12-29", "time": "10:00"}))
    await say("화요일 열 시 치과")
    assert (await say("아니")).text == "취소했어요."
    # 취소한 뒤의 '응'은 저장이 아니다
    await say("응")
    assert not vault.area("일정").exists()


async def test_다른_말을_하면_앞의_확인은_사라진다(say, model):
    model.script += [("add_event", {"name": "치과", "date": "2026-12-29"}), "네, 맑아요.", "네."]
    await say("화요일 치과")
    await say("내일 어때")
    await say("응")
    assert not vault.area("일정").exists()


async def test_일정을_찾아_날짜순으로_말한다():
    schedule.save("event", {"name": "치과", "date": "2026-12-29", "time": "10:00"})
    schedule.save("event", {"name": "분리수거", "date": "2026-12-03", "time": "20:00", "repeat": "매주"})
    schedule.save("anniversary", {"name": "친구 생일", "month_day": "12-27", "calendar": "양력"})
    found = await run("find_schedule", {"start": "2026-12-26", "end": "2027-01-01"})
    assert found.say == "3건 있어요. 모레 친구 생일, 12월 29일 화요일 오전 10시 치과, 12월 31일 목요일 오후 8시 분리수거예요."
    assert (await run("find_schedule", {"start": "2026-12-25", "end": "2027-12-25", "name": "친구생일"})).cards[0]["items"][0][
        "left"
    ] == "2일 뒤"


def test_사람이_잘못_고친_줄은_건너뛰고_몇_번째_줄인지_알린다():
    schedule.save("event", {"name": "치과", "date": "2026-12-29"})
    path = vault.area("일정")
    path.write_text(path.read_text() + "| 이상한 줄 | 내일쯤 | | | |\n", encoding="utf-8")
    today = store.now().date()
    events, bad = schedule.between(today, today + timedelta(days=30))
    assert [e["name"] for e in events] == ["치과"] and bad == [len(path.read_text().splitlines())]
    assert "이상한 줄" in path.read_text()


@pytest.mark.parametrize(
    "args", [{"name": "x", "date": "2026-13-40"}, {"name": "", "date": "2026-12-29"}, {"name": "x", "date": "2026-12-29", "repeat": "가끔"}]
)
def test_화면이_보낸_이상한_값은_저장하지_않는다(args):
    with pytest.raises(SkillError):
        schedule.save("event", args)
    assert not vault.area("일정").exists()


def test_이름에_표를_깨는_글자가_있어도_한_줄로_적힌다():
    schedule.save("event", {"name": "회의 | 본관\n2층", "date": "2026-12-29"})
    assert "| 회의 / 본관 2층 | 2026-12-29 |" in text("일정")


async def test_할_일을_넣고_말로_끝낸다():
    assert (await run("add_todo", {"text": "우유 사기", "due": "2026-12-26"})).say == "우유 사기를 할 일에 넣었어요. 내일까지예요."
    await run("add_todo", {"text": "책 반납"})
    assert (await run("finish_todo", {"text": "우유 샀어"})).say == "우유 사기를 끝냈다고 표시했어요."
    assert "- [x] 우유 사기 (기한: 2026-12-26) (끝낸 날: 2026-12-25)" in text("할 일")
    assert [t["text"] for t in todos.open_items()] == ["책 반납"]


async def test_그_사이_사람이_고친_줄은_덮어쓰지_않는다():
    todos.add("우유 사기")
    old = todos.open_items()[0]["line"]
    path = vault.area("할 일")
    path.write_text(path.read_text().replace("우유 사기", "우유 두 개 사기"), encoding="utf-8")
    assert todos.mark(old, True) is False and "- [ ] 우유 두 개 사기" in path.read_text()


@pytest.mark.parametrize(
    "args, at",
    [
        ({"after_minutes": "30"}, "2026-12-25T20:10"),
        ({"time": "21:00"}, "2026-12-25T21:00"),
        # 이미 지난 시각이면 내일
        ({"time": "07:00"}, "2026-12-26T07:00"),
        # 오늘은 금요일 저녁이라 평일 아침은 월요일부터
        ({"time": "09:00", "repeat": "평일"}, "2026-12-28T09:00"),
        ({"time": "09:00", "date": "2027-01-02"}, "2027-01-02T09:00"),
    ],
)
async def test_짧은_알림의_시각(args, at):
    await run("remind", {"text": "약 먹기", **args})
    assert reminders.pending()[0]["at"] == at


@pytest.mark.parametrize(
    "args", [{}, {"after_minutes": "-5"}, {"after_minutes": "곧"}, {"time": "25:00"}, {"time": "09:00", "date": "2026-12-01"}]
)
async def test_알_수_없는_시각은_예약하지_않는다(args):
    with pytest.raises(SkillError):
        await run("remind", {"text": "약", **args})
    assert reminders.pending() == []


@pytest.mark.parametrize(
    "said, amount",
    [
        ("9000", 9000),
        ("9,000원", 9000),
        ("1만 2천원", 12000),
        ("3.5만", 35000),
        ("만", None),
        ("-5000", -5000),
        ("공짜", None),
        ("2만3천4백", 23400),
    ],
)
def test_금액을_읽는다(said, amount):
    if amount is None:
        with pytest.raises(SkillError):
            money.won(said)
    else:
        assert money.won(said) == amount


async def test_가계부_합계는_코드가_계산한다():
    for name, amount, group in (
        ("점심", "9000", "식비"),
        ("택시", "12,300", "교통"),
        ("저녁", "2만1천", "식비"),
        ("환불", "-3000", "식비"),
    ):
        await run("add_expense", {"name": name, "amount": amount, "group": group})
    found = await run("sum_expenses", {"group": "식비"})
    assert found.say == "이번 달 식비는 3건, 모두 27,000원이에요."
    assert (await run("sum_expenses", {})).cards[0]["total"] == 39300
    assert "| 2026-12-25 | 점심 | 식비 | 9000 |" in vault.monthly("가계부", "2026-12").read_text()


async def test_건강_기록을_적고_모아_본다():
    await run("add_health", {"name": "걷기", "value": "30분"})
    await run("add_health", {"name": "걷기", "value": "20분", "date": "2026-12-24"})
    assert "모두 50분" in (await run("show_health", {"name": "걷기"})).say


async def test_모르는_일과_빠진_인자는_하지_않는다():
    for name, args in (("rm", {}), ("add_todo", {}), ("add_todo", ["우유"])):
        with pytest.raises(SkillError):
            await run(name, args)


async def test_되풀이_알림은_다음_차례로_넘어간다(clock):
    await run("remind", {"text": "약", "time": "21:00", "repeat": "매일"})
    # 사흘 꺼져 있었어도 지난 것을 세 번 울리지 않는다
    clock.now = datetime(2026, 12, 28, 22, 0)
    reminders.advance(reminders.pending()[0])
    assert reminders.pending()[0]["at"] == "2026-12-29T21:00"


def test_문서_폴더_밖은_읽지_못한다(tmp_path):
    (tmp_path / "밖.md").write_text("비밀")
    config.VAULT_DIR.mkdir()
    (config.VAULT_DIR / "링크.md").symlink_to(tmp_path / "밖.md")
    (config.VAULT_DIR / ".obsidian").mkdir()
    (config.VAULT_DIR / ".obsidian" / "a.md").write_text("설정")
    assert [vault.inside(p) for p in ("../밖.md", "링크.md", ".obsidian/a.md", "/etc/hosts")] == [None] * 4
