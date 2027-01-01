from datetime import datetime

import pytest

from deokbae import backup, briefing, config, jobs, push, store, vault
from deokbae.skills import reminders, run, schedule, todos, trips, weather


def at(clock, text):
    clock.now = datetime.fromisoformat(text)


async def ticks(clock, *times):
    for t in times:
        at(clock, t)
        await jobs.schedule_alerts(clock.now)


async def test_음력_생신을_7일_전과_전날과_당일_아침에_한_번씩_알린다(clock, sent):
    schedule.save("anniversary", {"name": "어머니 생신", "month_day": "09-03", "calendar": "음력", "memo": "전화하기"})
    await ticks(
        clock,
        "2027-09-25T08:59",
        "2027-09-25T09:00",
        "2027-09-25T09:01",
        "2027-09-28T09:00",
        "2027-10-01T09:00",
        "2027-10-02T09:00",
        "2027-10-02T20:00",
    )
    assert [s["body"] for s in sent] == ["10월 2일 토요일 · 전화하기", "내일 · 전화하기", "오늘 · 전화하기"]


async def test_꺼져_있던_동안의_알림은_놓친_알림으로_보낸다(clock, sent):
    schedule.save("event", {"name": "치과", "date": "2027-01-08", "time": "10:00"})
    await ticks(clock, "2027-01-07T15:00")
    assert sent[0]["title"] == "놓친 알림: 치과"
    # 이틀 넘게 지난 것은 보내지 않는다
    sent.clear()
    await ticks(clock, "2027-01-10T15:00")
    assert sent == []


async def test_받는_기기가_없으면_보낸_것으로_치지_않는다(clock, sent, monkeypatch):
    schedule.save("event", {"name": "치과", "date": "2027-01-08"})
    working = push.send

    async def nobody(*_, **__):
        return False

    monkeypatch.setattr(push, "send", nobody)
    await ticks(clock, "2027-01-08T09:00")
    monkeypatch.setattr(push, "send", working)
    await ticks(clock, "2027-01-08T09:05")
    assert len(sent) == 1


async def test_날마다_하는_일은_며칠_전부터_알리지_않는다(clock, sent):
    schedule.save("event", {"name": "스트레칭", "date": "2027-01-04", "repeat": "매일"})
    await ticks(clock, "2027-01-03T09:00", "2027-01-04T09:00", "2027-01-05T09:00")
    assert [s["body"] for s in sent] == ["오늘", "오늘"]


async def test_짧은_알림은_제때_한_번_보내고_다시_알릴_수_있다(clock, sent):
    await run("remind", {"text": "빨래 꺼내기", "after_minutes": "30"})
    for t in ("2026-12-25T20:09:50", "2026-12-25T20:10:05", "2026-12-25T20:10:20"):
        at(clock, t)
        await jobs.reminder_alerts(clock.now)
    assert [s["title"] for s in sent] == ["빨래 꺼내기"]
    assert reminders.snooze(1)
    at(clock, "2026-12-25T20:21")
    await jobs.reminder_alerts(clock.now)
    assert len(sent) == 2 and reminders.pending() == []


def _forecast():
    days = ["2026-12-26", "2026-12-27"]
    hours = [f"{d}T{h:02}:00" for d in days for h in range(24)]
    return {
        "daily": {
            "time": days,
            "weather_code": [61, 0],
            "temperature_2m_max": [4.4, 6],
            "temperature_2m_min": [-2.6, 0],
            "precipitation_probability_max": [80, None],
            "wind_speed_10m_max": [9.2, 3],
        },
        "hourly": {
            "time": hours,
            "temperature_2m": [1.2] * 48,
            "precipitation_probability": [30] * 48,
            "weather_code": [61] * 48,
            "wind_speed_10m": [3.0] * 48,
        },
    }


@pytest.fixture
def sky(monkeypatch):
    store.save_settings({"place": "가상시", "lat": 37.5, "lon": 127.0})

    async def get(url, params):
        return _forecast()

    monkeypatch.setattr(weather, "_get", get)


async def test_아침_브리핑은_날씨_일정_할_일_기념일_순서다(clock, sent, sky):
    schedule.save("event", {"name": "치과", "date": "2026-12-26", "time": "10:00"})
    schedule.save("anniversary", {"name": "친구 생일", "month_day": "12-30", "calendar": "양력"})
    todos.add("우유 사기", "2026-12-26")
    todos.add("언젠가 할 일")
    at(clock, "2026-12-26T08:00")
    await jobs.tick()
    await jobs.tick()
    assert [s["body"] for s in sent if s["title"] == "아침 브리핑"] == [
        "오늘 가상시 날씨는 비, -3도에서 4도야. 비 올 확률은 80퍼센트야. 바람은 초속 9미터까지 불어. "
        "오늘은 오전 10시 치과가 있어. 오늘까지 할 일은 우유 사기가 있어. 12월 30일 수요일 친구 생일도 다가와."
    ]
    assert [c["kind"] for c in store.messages()[-1]["cards"]] == ["weather", "schedule", "todos", "schedule"]


async def test_날씨를_못_받으면_빼고_그렇다고_적는다(clock):
    store.save_settings({"place": "가상시", "lat": 37.5, "lon": 127.0})

    async def broken(url, params):
        raise weather.httpx.ConnectError("끊김")

    weather_get, weather._get = weather._get, broken
    try:
        assert (await briefing.morning())["text"] == "오늘 일정은 없어. 날씨는 받지 못해 뺐어."
    finally:
        weather._get = weather_get


async def test_저녁_정리는_남은_일과_내일을_알린다(clock, sky):
    todos.add("보험 서류", "2026-12-25")
    todos.add("책 반납")
    todos.mark(todos.open_items()[1]["line"], True)
    made = await briefing.evening()
    assert made["text"].startswith("오늘 1가지를 끝냈어. 보험 서류가 남았어. 내일로 미룰 수 있어. 내일 일정은 없어. 내일 가상시 날씨는 비")
    card = made["cards"][0]
    assert todos.postpone(card["items"][0]["line"], datetime.fromisoformat(card["postpone"]).date())
    assert todos.open_items()[0]["due"] == "2026-12-26"


async def test_세_시간_넘게_늦은_브리핑은_보내지_않는다(clock, sent):
    at(clock, "2026-12-26T11:30")
    await jobs.tick()
    assert [s for s in sent if "브리핑" in s["title"]] == []


async def test_새벽에_한_번_백업하고_되살릴_수_있는지_본다(clock, sent):
    vault.new_note("소중한 메모")
    store.add_message("user", "안녕")
    push.keys()
    at(clock, "2026-12-26T04:00")
    await jobs.tick()
    at(clock, "2026-12-26T05:00")
    await jobs.tick()
    assert len(backup.files()) == 1 and sent == []
    assert backup.check(backup.files()[0]) == {"documents": 1, "messages": 1}
    assert backup.files()[0].stat().st_mode & 0o077 == 0


def test_깨진_백업을_알아본다():
    path = backup.make()
    path.write_bytes(path.read_bytes()[:200])
    with pytest.raises(backup.BackupError):
        backup.check(path)


def test_백업은_30개만_둔다(clock):
    for n in range(33):
        at(clock, f"2027-01-01T04:{n:02}")
        backup.make()
    assert len(backup.files()) == backup.KEEP and backup.files()[-1].name.startswith("deokbae-20270101-0432")


async def test_알림_하나가_실패해도_나머지는_보낸다(clock, sent, monkeypatch):
    monkeypatch.setattr(jobs, "reminder_alerts", lambda now: 1 / 0)
    schedule.save("event", {"name": "치과", "date": "2026-12-26"})
    at(clock, "2026-12-26T09:00")
    await jobs.tick()
    assert "치과" in [s["title"] for s in sent] and config.BACKUP_DIR.exists()


async def test_다음_출조를_반말로_알려_준다(monkeypatch):
    trip = {
        "name": "주꾸미 선상",
        "date": "2026-12-30",
        "time": "05:00",
        "place": "가상항",
        "when": "12월 30일 수요일",
        "lat": None,
        "lon": None,
        "gear": ["릴"],
    }

    async def upcoming():
        return [trip], "2026-12-25T19:00:00"

    monkeypatch.setattr(trips, "upcoming", upcoming)
    monkeypatch.setattr(trips, "ready", lambda: True)
    answer = await run("find_trips", {})
    assert "가상항, 주꾸미 선상이야. 아직 안 챙긴 장비가 1개 있어." in answer.say
