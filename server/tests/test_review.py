"""2027-01-01 코드 리뷰에서 찾은 잘못이 되살아나지 않게 한다"""

import sqlite3
from datetime import datetime

import pytest

from deokbae import chat, config, jobs, manner, store, vault, voice
from deokbae.skills import health, memory, money, reminders, run, schedule, todos, trips


def at(clock, when):
    clock.now = datetime.fromisoformat(when)


async def test_같은_날_이름이_같은_일정도_따로_알린다(clock, sent):
    for time in ("10:00", "15:00"):
        schedule.save("event", {"name": "회의", "date": "2026-12-26", "time": time})
    at(clock, "2026-12-26T09:00")
    await jobs.schedule_alerts(clock.now)
    assert sorted(s["body"] for s in sent) == ["오늘 오전 10시", "오늘 오후 3시"]


def test_매월_31일_알림은_짧은_달을_지나도_31일이다(clock):
    reminders.add("월세", datetime(2027, 1, 31, 9), "매월")
    seen = []
    for _ in range(3):
        row = reminders.pending()[0]
        at(clock, row["at"])
        reminders.advance(row)
        seen.append(reminders.pending()[0]["at"][:10])
    assert seen == ["2027-02-28", "2027-03-31", "2027-04-30"]


def test_보내는_사이에_다시_예약한_알림은_지우지_않는다(clock):
    reminders.add("빨래", datetime(2026, 12, 25, 19, 40))
    row = reminders.pending()[0]
    reminders.snooze(row["id"])
    reminders.advance(row)
    assert reminders.pending()[0]["at"] == "2026-12-25T19:50"


def test_예전_DB에도_새_칸을_더한다():
    config.DATA_DIR.mkdir(parents=True)
    with sqlite3.connect(config.DATA_DIR / "deokbae.db") as con:
        con.execute("create table reminders (id integer primary key, text text, at text, repeat text default '', done integer default 0)")
    reminders.add("물", datetime(2026, 12, 26, 9))
    assert reminders.pending()[0]["first"] == "2026-12-26"


def test_질문을_지우면_틀렸다고_모은_질문도_지운다():
    asked = store.add_message("user", "비밀 질문")
    answer = store.add_message("assistant", "답")
    store.add_feedback(answer, "답", "")
    store.delete_message(asked)
    assert store.feedback() == []


def test_첫_표에만_읽고_쓴다():
    path = vault.monthly("가계부", "2026-12")
    vault.write(
        path,
        [
            "| 날짜 | 분류 | 내용 | 금액 |",
            "|---|---|---|---|",
            "| 2026-12-01 | 식비 | 점심 | 9000 |",
            "",
            "| 항목 | 예산 |",
            "|---|---|",
            "| 식비 | 100000 |",
        ],
    )
    assert [e["amount"] for e in money.entries("2026-12")] == [9000]
    vault.add_row(path, "", ["날짜"], ["2026-12-02", "식비", "저녁", "8000"], [])
    assert vault.read(path)[3].startswith("| 2026-12-02")


async def test_새_기록_문서는_머리말_뒤에_표를_만든다():
    await run("add_health", {"name": "걷기", "value": "30분"})
    lines = vault.read(vault.monthly("건강", "2026-12"))
    assert lines[0] == "---" and lines.index("---", 1) < next(i for i, x in enumerate(lines) if x.startswith("|"))
    assert health.entries()[0]["value"] == "30분"


async def test_앞으로_적은_건강_기록은_최근에_넣지_않는다():
    for day in ("2026-12-24", "2026-12-26"):
        await run("add_health", {"name": "걷기", "value": "30분", "date": day})
    assert [e["date"] for e in health.entries()] == ["2026-12-24"]


def test_달력에_없는_날은_받지_않는다():
    assert schedule._month_day("02-31") is None and schedule._month_day("02-29") == (2, 29)
    assert schedule._month_day("09-31", True) is None and schedule._month_day("09-30", True) == (9, 30)


async def test_끝냈다는_표시가_실패하면_했다고_하지_않는다(monkeypatch):
    todos.add("우유 사기")
    monkeypatch.setattr(todos, "mark", lambda *_: False)
    assert "바뀌었어" in (await run("finish_todo", {"text": "우유"})).say


@pytest.mark.parametrize("text", ["우리 집은 가상동 12-3", "가상리 45번지에 산다"])
def test_지번_주소는_기억하지_않는다(text):
    assert memory.secret(text)


def test_지번처럼_보이지_않는_말은_기억한다():
    assert not memory.secret("가상동 맛집을 좋아함") and not memory.secret("활동 3가지를 좋아함")


def test_보관함_밖을_가리키는_링크는_찾지_않는다(tmp_path):
    from deokbae.skills import docs

    (tmp_path / "밖.md").write_text("바깥비밀")
    config.VAULT_DIR.mkdir(parents=True)
    (config.VAULT_DIR / "링크.md").symlink_to(tmp_path / "밖.md")
    assert docs.search("바깥비밀") == []


async def test_암호화하지_않은_출조_주소에는_접속하지_않는다(monkeypatch):
    for name, value in {"URL": "http://example.com", "KEY": "k", "EMAIL": "e", "PASSWORD": "p"}.items():
        monkeypatch.setenv(f"NGMG_{name}", value)
    with pytest.raises(trips.SkillError, match="https"):
        await trips.upcoming()


async def test_확인_카드는_한_번만_저장하고_다른_화면의_응으로는_저장하지_않는다(model, say, client):
    model.script.append(("add_event", {"name": "치과", "date": "2026-12-29"}))
    card = (await say("29일 치과")).cards[0]
    model.script.append("응?")
    assert "저장했어" not in "".join([e.get("text", "") async for e in chat.respond("응", card_id="다른카드")])
    for _ in range(2):
        assert (
            client.post("/api/confirm", json={"action": "event", "args": card["args"], "id": card["id"]}).json()["text"]
            == "치과, 저장했어."
        )
    assert sum("치과" in x for x in vault.read(vault.area("일정"))) == 1


def test_주소만_공유한_할_일도_저장한다(client):
    share = {"id": "share-todo", "kind": "todo", "url": "https://example.com/a"}
    assert client.post("/api/share", json=share).status_code == 200
    assert todos.open_items()[0]["text"] == "https://example.com/a"


def test_부르기만_한_문장과_낱말_경계():
    store.save_settings({"my_name": "유리"})
    talking = manner.Filter()
    assert (talking.feed("유리야. 우산 챙겨. ") + talking.finish()).strip() == "우산 챙겨."
    assert manner.without_call("덕배형제가 나오는 문서") == "덕배형제가 나오는 문서"


async def test_목소리를_켜지_못하면_기다리던_문장도_다시_켜지_않는다(monkeypatch):
    import asyncio

    talker, tried = voice.Talker(), []

    async def start():
        tried.append(1)
        talker.broken = True
        raise voice.VoiceError("안 켜짐")

    monkeypatch.setattr(talker, "_start", start)
    assert await asyncio.gather(*(talker.read("안녕") for _ in range(3))) == [None] * 3 and len(tried) == 1
