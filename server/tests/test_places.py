from urllib.parse import unquote

import pytest

from deokbae.skills import places, run, weather


@pytest.fixture
def map_(monkeypatch):
    """카카오와 장소 찾기를 흉내 낸다. 물은 것을 모은다"""
    asked = []

    async def kakao(url, params):
        asked.append((url, params))
        if "directions" in url:
            return {"routes": [{"summary": {"duration": 5400, "distance": 92300}}]}
        return {
            "documents": [
                {
                    "place_name": "별빛횟집",
                    "y": "34.746",
                    "x": "127.735",
                    "category_name": "음식점 > 횟집",
                    "place_url": "http://place.map.kakao.com/1",
                }
            ]
        }

    async def locate(name):
        return {"place": name, "lat": 34.74, "lon": 127.73}

    monkeypatch.setattr(places, "_kakao", kakao)
    monkeypatch.setattr(weather, "locate", locate)
    return asked


async def test_위치를_모르면_동네_이름을_묻는다(say, model, map_):
    model.script.append(("find_nearby", {"what": "맛집"}))
    said = await say("근처 맛집")
    assert "동네 이름" in said.text and said.cards == []


async def test_키가_없으면_지도를_열어_준다(map_, monkeypatch):
    monkeypatch.delenv("KAKAO_REST_KEY", raising=False)
    found = await run("find_nearby", {"what": "횟집", "place": "가상시"})
    assert unquote(found.cards[0]["url"]) == "https://map.kakao.com/link/search/가상시 횟집" and map_ == []
    way = await run("find_way", {"to": "가상시"})
    assert unquote(way.cards[0]["url"]) == "https://map.kakao.com/link/to/가상시,34.74,127.73"


async def test_키가_있으면_가까운_곳과_걸리는_시간을_말한다(map_, monkeypatch):
    monkeypatch.setenv("KAKAO_REST_KEY", "k")
    token = places.position.set((34.745, 127.735))
    try:
        found = await run("find_nearby", {"what": "맛집"})
        assert "별빛횟집 111m" in found.say and found.cards[0]["items"][0]["url"].startswith("https://")
        way = await run("find_way", {"to": "별빛횟집"})
    finally:
        places.position.reset(token)
    assert way.say == "별빛횟집까지 차로 1시간 30분쯤 걸려. 거리는 92.3km야."
    assert "/link/by/car/내 위치,34.745,127.735/별빛횟집,34.746,127.735" in unquote(way.cards[0]["url"])


async def test_휴대폰_위치는_약_100m로_줄여_쓰고_기록에_남기지_않는다(client, model, map_):
    model.script.append(("find_way", {"to": "별빛횟집"}))
    lines = client.post("/api/chat", json={"text": "별빛횟집 어떻게 가", "lat": 37.123456, "lon": 127.654321}).text
    assert "37.123,127.654" in lines and "37.1234" not in lines
    kept = str(client.get("/api/messages").json())
    assert "별빛횟집" in kept and "37.12" not in kept
