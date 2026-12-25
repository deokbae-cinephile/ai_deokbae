import subprocess
from urllib.parse import unquote

import pytest

from deokbae import config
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


async def test_위치를_모르면_먼저_위치를_받는다(say, model, map_):
    model.script.append(("find_nearby", {"what": "맛집"}))
    said = await say("근처 맛집 알려 줘")
    assert said.cards[0]["kind"] == "locate" and map_ == []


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
    assert way.say == "별빛횟집까지 차로 1시간 30분쯤 걸려요. 거리는 92.3km예요."
    assert "/link/by/car/내 위치,34.745,127.735/별빛횟집,34.746,127.735" in unquote(way.cards[0]["url"])


async def test_휴대폰_위치는_약_100m로_줄여_쓰고_기록에_남기지_않는다(client, model):
    model.script.append("네.")
    client.post("/api/chat", json={"text": "안녕", "lat": 37.123456, "lon": 127.654321})
    assert "37.12" not in str(client.get("/api/messages").json())


async def test_저장소의_최근_작업을_읽는다(monkeypatch):
    folder = config.ROOT / "작업"
    repo = folder / "Sample-App"
    repo.mkdir(parents=True)

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo, check=True, capture_output=True)

    git("init", "-b", "main")
    (repo / "CHANGELOG.md").write_text("# Changelog\n\n## 1.1.0\n\n- 로그인 추가\n\n## 1.0.0\n\n- 처음\n")
    git("add", ".")
    git("commit", "-m", "feat: 로그인 추가")
    (repo / "새 파일.txt").write_text("x")
    monkeypatch.setenv("DEOKBAE_REPOS", str(folder))
    found = await run("project_status", {"project": "sample app"})
    assert "feat: 로그인 추가" in found.data and "커밋하지 않은 파일 1개" in found.data and "1.0.0" not in found.data
    assert found.cards[0]["items"][0]["name"] == "Sample-App"
    assert "찾지 못했어요" in (await run("project_status", {"project": "없는 것"})).say
