"""장소는 모두 지어낸 것이다"""

from urllib.parse import unquote

import pytest

from deokbae import store
from deokbae.skills import memory, run, web

FOUND = [
    {"title": "<b>별빛</b>국밥", "category": "한식>국밥", "roadAddress": "가상시 가상로 1", "mapx": "1277350000", "mapy": "347460000"},
    {"title": "달빛오이냉국", "category": "한식>냉국", "roadAddress": "가상시 가상로 2", "mapx": "1277400000", "mapy": "347500000"},
]


@pytest.fixture
def naver(monkeypatch):
    asked = []

    async def find(kind, query, count=5):
        asked.append((kind, query))
        return FOUND[:count]

    monkeypatch.setenv("NAVER_CLIENT_ID", "x")
    monkeypatch.setenv("NAVER_CLIENT_SECRET", "x")
    monkeypatch.setattr(web, "naver", find)
    return asked


async def test_지역을_말하면_찾아_주고_못_먹는_것은_뺀다(naver):
    memory.add("오이를 못 먹음", "취향")
    found = await run("find_nearby", {"what": "국밥", "place": "가상시"})
    assert found.say == "가상시 국밥은 별빛국밥 있어."
    assert [p["name"] for p in found.cards[0]["items"]] == ["별빛국밥"] and naver == [("local", "가상시 국밥")]


async def test_근처는_위치를_보내지_않고_지도_앱에서_찾는다(naver):
    card = (await run("find_nearby", {"what": "가까운 화장실"})).cards[0]
    assert unquote(card["open"]).startswith("nmap://search?query=공중화장실") and naver == []


@pytest.mark.parametrize(
    ("app", "start"),
    [("", "nmap://navigation?dlat=34.746"), ("티맵", "tmap://route?goalname="), ("카카오내비", "kakaomap://route?ep=34.746,127.735")],
)
async def test_목적지를_넣어_내비를_연다(naver, app, start):
    card = (await run("find_way", {"to": "별빛국밥", "app": app})).cards[0]
    assert card["open"].startswith(start) and len(card["links"]) == 3


async def test_길_안내에_쓸_앱을_정해_둘_수_있다(naver):
    store.save_settings({"navi": "티맵"})
    assert (await run("find_way", {"to": "별빛국밥"})).cards[0]["open"].startswith("tmap://")
    # 티맵은 차만 안내한다
    assert (await run("find_way", {"to": "별빛국밥", "by": "걷기"})).cards[0]["open"].startswith("nmap://route/walk")


async def test_휴대폰_위치는_기록에_남기지_않고_마지막_것만_줄여_둔다(client, model, naver):
    model.script.append(("find_way", {"to": "별빛국밥"}))
    client.post("/api/chat", json={"text": "별빛국밥 어떻게 가", "lat": 37.123456, "lon": 127.654321})
    kept = str(client.get("/api/messages").json())
    assert "별빛국밥" in kept and "37.12" not in kept
    assert store.settings()["here"] == [37.12, 127.65]


def test_검색어에서_이름을_빼고_번호는_보내지_않는다():
    store.save_settings({"my_name": "유리"})
    assert web.clean("유리 환율 전망") == "환율 전망"
    with pytest.raises(web.SkillError):
        web.clean("계좌 110-123-456789 조회")


async def test_네이버_결과는_모델에_넘기지_않고_목록으로만_보인다(monkeypatch):
    async def wiki(client, query):
        return [{"title": "환율", "text": "두 돈의 바꿈 비율", "url": "https://example.com/w", "date": "", "from": "위키백과"}]

    async def news(client, query):
        return []

    async def pages(query):
        return [{"title": "네이버에서 찾은 글", "url": "https://example.com/n", "date": "", "from": "네이버 검색"}]

    monkeypatch.setattr(web, "_wiki", wiki)
    monkeypatch.setattr(web, "_news", news)
    monkeypatch.setattr(web, "_naver_pages", pages)
    found = await web.look_up("환율")
    assert "바꿈 비율" in found.data and "네이버에서" not in found.data
    assert [c["title"] for c in found.cards] == ["검색: 환율", "네이버 검색"]


async def test_음식을_정하지_않으면_좋아하는_음식부터_찾는다(naver):
    memory.add("낚시를 좋아함", "취향")
    memory.add("국밥을 정말 좋아함", "취향")
    found = await run("find_nearby", {"what": "맛집", "place": "가상시"})
    assert found.say.startswith("국밥을 좋아하니까") and naver == [("local", "가상시 맛집"), ("local", "가상시 국밥")]
