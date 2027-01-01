"""주변 찾기와 길찾기. .env에 카카오 REST 키가 있으면 가게를 직접 찾고 차로 걸리는 시간을 재며, 없으면 카카오맵을 열어 준다.
밖으로 나가는 것은 찾는 말과, 사용자가 허락한 지금 위치(약 100m로 줄임)뿐이다"""

import math
import os
import re
from contextvars import ContextVar
from urllib.parse import quote

import httpx

from .. import store
from . import trips, weather
from .registry import Answer, SkillError, josa, skill

# 이번 물음과 함께 온 휴대폰의 위치. 저장하지 않는다
position: ContextVar[tuple[float, float] | None] = ContextVar("position", default=None)
WAYS = {"차": "car", "대중교통": "traffic", "걷기": "walk", "자전거": "bicycle"}


def _key() -> str:
    return os.getenv("KAKAO_REST_KEY") or ""


async def _kakao(url: str, params: dict) -> dict:
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get(url, params=params, headers={"Authorization": f"KakaoAK {_key()}"})
            response.raise_for_status()
            return response.json()
    except (httpx.HTTPError, ValueError) as e:
        raise SkillError("지금은 장소를 찾을 수 없어.") from e


def distance(a: tuple[float, float], b: tuple[float, float]) -> int:
    """두 곳 사이 직선거리(m)"""
    y = math.radians(b[0] - a[0])
    x = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return round(6371000 * math.hypot(x, y))


def far(meters: int) -> str:
    return f"{meters}m" if meters < 1000 else f"{meters / 1000:.1f}km"


async def _find(name: str, near: tuple[float, float] | None = None, count: int = 1, **more: str) -> list[dict]:
    """카카오에서 이름으로 찾는다"""
    params: dict = {"query": name, "size": count, **more}
    if near:
        params |= {"y": near[0], "x": near[1]}
    found = await _kakao("https://dapi.kakao.com/v2/local/search/keyword.json", params)
    return [
        {
            "name": p["place_name"],
            "address": p.get("road_address_name") or p.get("address_name", ""),
            "phone": p.get("phone", ""),
            "group": p.get("category_name", "").split(" > ")[-1],
            "url": p.get("place_url", "").replace("http://", "https://"),
            "lat": float(p["y"]),
            "lon": float(p["x"]),
        }
        for p in found.get("documents", [])
    ]


async def _where(place: str) -> dict:
    """장소 이름 → 좌표. 출조 장소, 카카오, 시·군 이름 순으로 찾는다"""
    try:
        for t in (await trips.upcoming())[0]:
            if place.replace(" ", "") in t["place"].replace(" ", "") and t["lat"] is not None:
                return {"name": t["place"], "lat": t["lat"], "lon": t["lon"]}
    except SkillError:
        pass
    if _key():
        if found := await _find(place):
            return found[0]
        raise SkillError(f"{josa(place, '을', '를')} 찾지 못했어.")
    spot = await weather.locate(place)
    return {"name": spot["place"], "lat": spot["lat"], "lon": spot["lon"]}


@skill(
    "주변의 맛집·카페·약국·주유소 같은 가게를 찾는다. '근처 맛집', '여수 횟집 추천'에 쓴다",
    ("what",),
    what="찾는 것(예: 맛집, 횟집, 카페, 약국)",
    place="사용자가 말한 지역이나 장소(근처·여기면 비움)",
)
async def find_nearby(what: str, place: str = "") -> Answer:
    here = position.get()
    if place:
        spot = await _where(place) if _key() else None
        center = (spot["lat"], spot["lon"]) if spot else None
        label = f"{place} 근처"
    elif here:
        center, label = here, "지금 있는 곳 근처"
    else:
        return Answer(say="어디 근처에서 찾을지 동네 이름을 말해 줘.")
    map_ = f"https://map.kakao.com/link/search/{quote(f'{place} {what}'.strip())}"
    if not _key():
        return Answer(
            say=f"{label} {josa(what, '은', '는')} 카카오맵에서 볼 수 있게 열어 줄게.",
            cards=[{"kind": "map", "title": f"{label} {what}", "url": map_}],
        )
    kind = {"맛집": "FD6", "음식점": "FD6", "카페": "CE7"}.get(what)
    more = {"radius": "2000", **({"category_group_code": kind} if kind else {})}
    found = await _find(what, center, 10, **more)
    for p in found:
        p["meters"] = distance(center, (p["lat"], p["lon"])) if center else 0
        p["far"] = far(p["meters"])
    if not found:
        return Answer(
            say=f"{label}에서 {josa(what, '을', '를')} 찾지 못했어.", cards=[{"kind": "map", "title": f"{what} 찾기", "url": map_}]
        )
    names = ", ".join(f"{p['name']} {p['far']}" for p in found[:3])
    return Answer(
        say=f"{label}에 {len(found)}곳이 있어. {names} 순이야.",
        cards=[{"kind": "places", "title": f"{label} {what}", "items": found, "url": map_}],
    )


@skill(
    "가는 길을 찾아 지도를 연다. '~ 어떻게 가', '~까지 얼마나 걸려'에 쓴다",
    ("to",),
    to="가려는 곳",
    start="출발하는 곳(지금 있는 곳이면 비움)",
    by=f"{'·'.join(WAYS)} 중 하나(말하지 않았으면 차)",
)
async def find_way(to: str, start: str = "", by: str = "차") -> Answer:
    mode = by if by in WAYS else "차"
    try:
        goal = await _where(to)
        origin = await _where(start) if start else None
    except SkillError:
        # 위치를 몰라도 지도에서 이어서 찾을 수 있게 한다
        url = f"https://map.kakao.com/link/search/{quote(to)}"
        return Answer(say=f"{josa(to, '을', '를')} 지도에서 찾아 줄게.", cards=[{"kind": "map", "title": to, "url": url}])
    here = position.get()
    begin = (origin["name"], origin["lat"], origin["lon"]) if origin else ("내 위치", *here) if here else None

    def point(name: str, lat: float, lon: float) -> str:
        return f"{quote(re.sub(r'[,/]', ' ', name))},{lat},{lon}"

    end = point(goal["name"], goal["lat"], goal["lon"])
    url = f"https://map.kakao.com/link/by/{WAYS[mode]}/{point(*begin)}/{end}" if begin else f"https://map.kakao.com/link/to/{end}"
    card = {
        "kind": "map",
        "title": f"{goal['name']}까지 {'대중교통으로' if mode == '대중교통' else {'차': '차로', '걷기': '걸어서', '자전거': '자전거로'}[mode]}",
        "url": url,
    }
    if begin and not origin:
        # 지금 위치의 좌표는 이번에만 쓰고 대화 기록에는 남기지 않는다
        card["kept_url"] = f"https://map.kakao.com/link/to/{end}"
    if not begin:
        return Answer(say=f"{goal['name']} 가는 길을 지도에 열어 줄게.", cards=[card])
    straight = distance((begin[1], begin[2]), (goal["lat"], goal["lon"]))
    say = f"{goal['name']}까지 직선으로 {far(straight)}야. 자세한 길은 지도에서 볼 수 있어."
    if mode == "차" and _key():
        try:
            route = await _kakao(
                "https://apis-navi.kakaomobility.com/v1/directions",
                {"origin": f"{begin[2]},{begin[1]}", "destination": f"{goal['lon']},{goal['lat']}", "summary": "true"},
            )
            total = route["routes"][0]["summary"]
            minutes = round(total["duration"] / 60)
            long = f"{minutes // 60}시간 {minutes % 60}분" if minutes >= 60 else f"{minutes}분"
            say = f"{goal['name']}까지 차로 {long}쯤 걸려. 거리는 {far(total['distance'])}야."
            card |= {"detail": f"{long} · {far(total['distance'])}", "at": store.stamp()}
        except SkillError, KeyError, IndexError, TypeError:
            pass
    return Answer(say=say, cards=[card])
