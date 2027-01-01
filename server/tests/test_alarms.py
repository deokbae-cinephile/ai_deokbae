"""휴대폰에 미리 맡기는 알림"""

from datetime import datetime

from deokbae import jobs, llm, store
from deokbae.skills import reminders, schedule, todos, weather


def alarms(client, kind):
    return [(a["at"], a["title"], a["body"]) for a in client.get("/api/alarms").json()["alarms"] if a["kind"] == kind]


def test_일정은_7일_전_전날_당일_아침에_알린다(client):
    schedule.save("event", {"name": "치과", "date": "2027-01-02", "time": "15:00"})
    assert alarms(client, "schedule") == [
        ("2026-12-26T09:00", "치과", "1월 2일 토요일 오후 3시"),
        ("2027-01-01T09:00", "치과", "내일 오후 3시"),
        ("2027-01-02T09:00", "치과", "오늘 오후 3시"),
    ]


def test_아침_일찍_있는_일은_한_시간_전에_알린다(client):
    schedule.save("event", {"name": "출조", "date": "2026-12-26", "time": "05:00"})
    assert alarms(client, "schedule") == [("2026-12-26T04:00", "출조", "오늘 오전 5시")]


def test_짧은_알림과_되풀이_알림을_미리_맡긴다(client):
    reminders.add("약", datetime(2026, 12, 26, 9), "매일")
    reminders.add("빨래", datetime(2026, 12, 25, 20, 10))
    found = alarms(client, "reminder")
    assert found[0][:2] == ("2026-12-25T20:10", "빨래") and len(found) == 15


def test_브리핑은_맥이_꺼졌을_때_읽을_글과_함께_맡긴다(client):
    schedule.save("event", {"name": "치과", "date": "2026-12-26", "time": "15:00"})
    todos.add("우유 사기", "2026-12-26")
    assert alarms(client, "briefing")[0] == ("2026-12-26T08:00", "아침 브리핑", "오늘 오후 3시 치과가 있어. 할 일은 우유 사기가 남았어.")
    assert alarms(client, "evening")[0] == ("2026-12-25T21:00", "저녁 정리", "내일 오후 3시 치과가 있어. 할 일은 우유 사기가 남았어.")
    store.save_settings({"private_push": True, "briefing": ""})
    assert alarms(client, "briefing") == [] and alarms(client, "evening")[0][2] == "앱에서 확인해 줘."


async def test_휴대폰이_맡았으면_맥은_보내지_않고_다음_차례로만_넘긴다(client, clock, sent):
    reminders.add("빨래", datetime(2026, 12, 25, 20, 10))
    client.get("/api/alarms")
    clock.now = datetime(2026, 12, 25, 20, 11)
    await jobs.reminder_alerts(clock.now)
    assert sent == [] and reminders.pending() == []


def test_멀리_있으면_지금_있는_곳의_날씨를_본다(client):
    store.save_settings({"place": "가상구", "lat": 37.58, "lon": 126.94})
    assert weather.spot()["place"] == "가상구"
    client.post("/api/here", json={"lat": 37.5512, "lon": 126.9812})
    assert weather.spot()["place"] == "가상구"
    client.post("/api/here", json={"lat": 34.7412, "lon": 127.7412})
    assert weather.spot() == {"place": "지금 있는 곳", "lat": 34.74, "lon": 127.74}


def test_있는_모델만_고를_수_있다(client, monkeypatch):
    async def models():
        return ["작은-모델"]

    monkeypatch.setattr(llm, "models", models)
    assert client.put("/api/settings", json={"model": "없는-모델"}).status_code == 422
    assert client.put("/api/settings", json={"model": "작은-모델"}).json()["model"] == "작은-모델" and llm.model() == "작은-모델"


def test_기억과_기록을_한_번에_본다(client):
    body = client.get("/api/records").json()
    assert body["memory"] == [] and body["money"]["total"] == 0 and body["health"]["items"] == []


def test_출조도_미리_알린다(client, monkeypatch):
    async def upcoming():
        return [{"name": "선상", "place": "가상항", "date": "2026-12-27", "time": "05:00"}], ""

    monkeypatch.setattr("deokbae.skills.trips.upcoming", upcoming)
    assert alarms(client, "schedule") == [
        ("2026-12-26T09:00", "가상항 출조", "내일 오전 5시"),
        ("2026-12-27T04:00", "가상항 출조", "오늘 오전 5시"),
    ]
