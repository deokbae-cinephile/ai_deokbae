"""나가기 전 알림과 출조 전날 챙김. 장소와 일정은 지어낸 것이다"""

from datetime import date

import pytest

from deokbae import briefing, dates, leave, store, vault
from deokbae.skills import places, run, schedule, trips, weather


@pytest.fixture
def home(monkeypatch):
    store.save_settings({"place": "가상구", "lat": 37.58, "lon": 126.94})
    asked = []

    async def where(place):
        asked.append(place)
        return {"name": place, "lat": 37.50, "lon": 127.04}

    monkeypatch.setattr(places, "where", where)
    return asked


def going(client):
    return [a for a in client.get("/api/alarms").json()["alarms"] if a["kind"] == "leave"]


def test_장소가_있는_일정은_나갈_때를_알린다(client, home):
    schedule.save("event", {"name": "치과", "date": "2026-12-26", "time": "15:00", "place": "가상치과"})
    schedule.save("event", {"name": "통화", "date": "2026-12-26", "time": "16:00"})
    found = going(client)
    # 직선 12.5km → 길 17km → 시속 25km로 40분, 나설 시간 10분
    assert [(a["at"], a["title"]) for a in found] == [("2026-12-26T14:10", "치과, 10분 안에 나가면 돼")]
    assert "40분쯤" in found[0]["body"] and "어림" in found[0]["body"] and found[0]["open"].startswith("nmap://navigation")
    going(client)
    assert home == ["가상치과"]  # 좌표는 한 번만 찾는다
    store.save_settings({"leave": False})
    assert going(client) == []


def test_곧_있을_일은_지금_있는_곳에서_잰다(client, home):
    schedule.save("event", {"name": "저녁", "date": "2026-12-25", "time": "21:00", "place": "가상식당"})
    client.post("/api/here", json={"lat": 37.501, "lon": 127.041})
    assert going(client) == []  # 이미 그 근처에 있다


@pytest.mark.parametrize(("meters", "want"), [(1000, 5), (12500, 40), (300_000, 325)])
def test_걸리는_시간을_어림한다(meters, want):
    assert leave.minutes(meters) == want


def test_예전_일정_표에_장소_칸을_더한다():
    path = vault.area("일정")
    old = "| 회의 | 2026-12-28 | 10:00 |  | 노트북 |"
    vault.write(path, ["## 일정", "| 이름 | 날짜 | 시각 | 되풀이 | 메모 |", "|---|---|---|---|---|", old])
    schedule.save("event", {"name": "치과", "date": "2026-12-29", "time": "15:00", "place": "가상치과", "memo": "신분증"})
    found, bad = schedule.between(date(2026, 12, 28), date(2026, 12, 29))
    assert [(e["name"], e["place"], e["memo"]) for e in found] == [("회의", "", "노트북"), ("치과", "가상치과", "신분증")] and bad == []


async def test_장소를_말하면_확인_카드에_보인다():
    card = (await run("add_event", {"name": "치과", "date": "2026-12-29", "time": "15:00", "place": "가상치과"})).cards[0]
    assert card["detail"].endswith("치과(가상치과)") and card["args"]["place"] == "가상치과"


@pytest.mark.parametrize(
    ("day", "lat", "lon", "want"),
    [
        # 2027-02-07은 음력 1월 1일
        ("2027-02-07", 37.4, 126.6, "7물"),
        ("2027-02-07", 34.7, 127.7, "8물"),
        ("2027-02-14", 37.4, 126.6, "조금"),
        ("2027-02-15", 37.4, 126.6, "무시"),
        ("2027-02-14", 34.7, 127.7, "조금"),
        ("2027-02-16", 37.4, 126.6, "1물"),
        ("2027-02-15", 34.7, 127.7, "1물"),
        ("2027-02-07", 37.8, 129.0 + 0.3, ""),
    ],
)
def test_물때는_음력으로_센다(day, lat, lon, want):
    assert dates.tide(date.fromisoformat(day), lat, lon) == want


async def test_출조_전날_물때와_바람과_준비물을_알린다(client, monkeypatch):
    trip = {
        "name": "선상",
        "place": "가상항",
        "date": "2026-12-26",
        "time": "05:00",
        "lat": 34.7,
        "lon": 127.7,
        "gear": ["릴", "구명조끼"],
        "memo": "",
    }

    async def upcoming():
        return [trip], "2026-12-25T19:00"

    async def forecast(lat, lon):
        return {}, "2026-12-25T19:00"

    async def waves(lat, lon, on):
        return 1.8

    monkeypatch.setattr(trips, "upcoming", upcoming)
    monkeypatch.setattr(weather, "forecast", forecast)
    monkeypatch.setattr(
        weather, "summary", lambda data, on: {"date": str(on), "sky": "맑음", "low": -2, "high": 5, "rain": 0, "wind": 6, "hours": []}
    )
    monkeypatch.setattr(weather, "waves", waves)
    text = (await briefing.fishing())["text"]
    assert text.startswith("내일 오전 5시 가상항 출조야. 물때는 ") and "초속 6미터" in text and "파도는 1.8미터" in text
    assert "배가 뜨는지" in text and "안 챙긴 것은 릴, 구명조끼야." in text
    assert client.get("/api/briefing/fishing").json()["text"] == text


def test_출조_전날_저녁_7시에_울리고_눌러서_읽는다(client, monkeypatch):
    async def upcoming():
        return [{"name": "선상", "place": "가상항", "date": "2026-12-28", "time": "05:00", "lat": None, "lon": None}], ""

    monkeypatch.setattr(trips, "upcoming", upcoming)
    eve = [a for a in client.get("/api/alarms").json()["alarms"] if a["kind"] == "fishing"]
    assert [(a["at"], a["read"]) for a in eve] == [("2026-12-27T19:00", True)]
