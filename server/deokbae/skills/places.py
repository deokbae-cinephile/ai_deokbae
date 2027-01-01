"""주변 찾기와 길찾기. 장소는 네이버에서 찾고, 길 안내는 휴대폰의 네이버 지도·티맵·카카오맵을 목적지를 넣은 채로 연다.
밖으로 나가는 것은 찾는 말뿐이다. 지금 위치는 거리 계산에만 쓰고 보내지 않는다"""

import html
import math
import re
from contextvars import ContextVar
from urllib.parse import quote

import httpx

from .. import store
from . import memory, trips, weather, web
from .registry import Answer, SkillError, josa, skill

# 이번 물음과 함께 온 휴대폰의 위치. 대화 기록에 남기지 않는다
position: ContextVar[tuple[float, float] | None] = ContextVar("position", default=None)
WAYS = ("차", "대중교통", "걷기", "자전거")
APPS = ("네이버 지도", "티맵", "카카오맵")
APP_ID = "io.github.deokbae"
# 네이버 장소 분류 가운데 먹는 곳
_FOOD = re.compile(r"음식점|한식|중식|일식|양식|분식|아시아|육류|해물|생선|뷔페|국수|치킨|피자|카페|술집")


def distance(a: tuple[float, float], b: tuple[float, float]) -> int:
    """두 곳 사이 직선거리(m)"""
    y = math.radians(b[0] - a[0])
    x = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return round(6371000 * math.hypot(x, y))


def far(meters: int) -> str:
    return f"{meters}m" if meters < 1000 else f"{meters / 1000:.1f}km"


def _search_link(query: str) -> str:
    return f"https://map.naver.com/p/search/{quote(query)}"


async def _find(query: str, count: int = 5) -> list[dict]:
    try:
        items = await web.naver("local", web.clean(query), count)
    except (httpx.HTTPError, ValueError) as e:
        raise SkillError("지금은 장소를 찾을 수 없어.") from e
    found = []
    for i in items:
        name = html.unescape(re.sub(r"<[^>]+>", "", i.get("title", "")))
        address = i.get("roadAddress") or i.get("address", "")
        try:
            # 네이버는 좌표를 천만 배 한 정수로 준다
            lat, lon = int(i["mapy"]) / 1e7, int(i["mapx"]) / 1e7
        except KeyError, ValueError:
            continue
        kinds = i.get("category", "")
        group = kinds.split(">")[-1].strip()
        found.append(
            {
                "name": name,
                "address": address,
                "group": group,
                "url": _search_link(f"{name} {address}"),
                "lat": lat,
                "lon": lon,
                "food": bool(_FOOD.match(kinds)),
            }
        )
    return found


async def where(place: str) -> dict:
    """장소 이름 → 좌표. 출조 장소, 네이버, 시·군 이름 순으로 찾는다"""
    try:
        for t in (await trips.upcoming())[0]:
            if place.replace(" ", "") in t["place"].replace(" ", "") and t["lat"] is not None:
                return {"name": t["place"], "lat": t["lat"], "lon": t["lon"]}
    except SkillError:
        pass
    if web.has_naver() and (found := await _find(place, 1)):
        return found[0]
    spot = await weather.locate(place)
    return {"name": spot["place"], "lat": spot["lat"], "lon": spot["lon"]}


@skill(
    "맛집·카페·약국·주유소·화장실 같은 곳을 찾는다. '근처 맛집', '여수 횟집 추천', '가까운 화장실'에 쓴다. 사용자가 좋아하는 음식을 알고 있고 음식을 정하지 않았으면 그 음식으로 찾는다",
    ("what",),
    what="찾는 것(예: 국밥, 횟집, 카페, 약국, 화장실)",
    place="사용자가 말한 지역이나 장소(근처·여기면 비움)",
)
async def find_nearby(what: str, place: str = "") -> Answer:
    if "화장실" in what:
        what = "공중화장실"
    avoid = memory.avoids()
    if hit := next((a for a in avoid if a in what), None):
        return Answer(say=f"{josa(hit, '은', '는')} 피한다고 기억하고 있어. 다른 것으로 찾아 줄까?")
    if not place:
        # 네이버 검색은 위치를 받지 않으므로, 지금 위치를 아는 지도 앱에서 바로 찾게 한다
        link = f"nmap://search?query={quote(what)}&appname={APP_ID}"
        return Answer(
            say=f"지금 있는 곳 근처 {what}, 지도에서 보여 줄게.",
            cards=[
                {
                    "kind": "map",
                    "title": f"근처 {what}",
                    "url": _search_link(what),
                    "open": link,
                    "links": [{"name": "네이버 지도", "url": link}],
                }
            ],
        )
    query = f"{place} {what}"
    found, liked = await _find(query), ""
    if what.replace(" ", "") in ("맛집", "음식점", "식당", "밥집"):
        # 음식을 정하지 않았으면 좋아하는 음식부터 찾는다 (낚시처럼 음식이 아닌 것은 결과에 음식점이 없어 빠진다)
        for like in memory.likes()[:3]:
            if mine := [p for p in await _find(f"{place} {like}", 3) if p["food"]]:
                found, liked = mine + [p for p in found if p["name"] not in {m["name"] for m in mine}], like
                break
    found = [p for p in found if not any(a in p["name"] + p["group"] for a in avoid)]
    more = {"kind": "map", "title": f"{query} 더 보기", "url": _search_link(query)}
    if not found:
        return Answer(say=f"{place}에서 {josa(what, '을', '를')} 찾지 못했어. 지도에서 더 찾아볼 수 있어.", cards=[more])
    if here := position.get():
        for p in found:
            p["far"] = far(distance(here, (p["lat"], p["lon"])))
    names = ", ".join(p["name"] for p in found[:3])
    # 평점은 네이버가 주지 않아 지도에서 확인한다
    said = f"{josa(liked, '을', '를')} 좋아하니까 그쪽부터 골랐어." if liked else f"{place} {josa(what, '은', '는')}"
    return Answer(
        say=f"{said} {names} 있어.",
        cards=[{"kind": "places", "title": query, "items": found[:5], "url": more["url"]}],
    )


def _app_links(goal: dict, by: str) -> dict[str, str]:
    name, lat, lon = quote(goal["name"]), goal["lat"], goal["lon"]
    to = f"dlat={lat}&dlng={lon}&dname={name}&appname={APP_ID}"
    way = {"차": f"navigation?{to}", "대중교통": f"route/public?{to}", "걷기": f"route/walk?{to}", "자전거": f"route/bicycle?{to}"}[by]
    kakao = {"차": "CAR", "대중교통": "PUBLICTRANSIT", "걷기": "FOOT", "자전거": "BICYCLE"}[by]
    links = {"네이버 지도": f"nmap://{way}", "카카오맵": f"kakaomap://route?ep={lat},{lon}&by={kakao}"}
    if by == "차":
        links["티맵"] = f"tmap://route?goalname={name}&goalx={lon}&goaly={lat}"
    return links


def app_link(goal: dict, by: str = "차") -> str:
    """설정한 앱으로 길 안내를 여는 주소"""
    links = _app_links(goal, by)
    return links.get(store.settings()["navi"]) or links["네이버 지도"]


@skill(
    "가는 길을 안내할 지도나 내비를 연다. '~ 어떻게 가', '~까지 길 안내해 줘', '티맵으로 ~ 가자'에 쓴다",
    ("to",),
    to="가려는 곳",
    by=f"{'·'.join(WAYS)} 중 하나(말하지 않았으면 차)",
    app=f"{'·'.join(APPS)} 중 하나(말하지 않았으면 비움)",
)
async def find_way(to: str, by: str = "차", app: str = "") -> Answer:
    by = by if by in WAYS else "차"
    wanted = next((a for a in APPS if app and app.replace(" ", "")[:3] == a.replace(" ", "")[:3]), "") or store.settings()["navi"]
    try:
        goal = await where(to)
    except SkillError:
        return Answer(say=f"{josa(to, '을', '를')} 지도에서 찾아 줄게.", cards=[{"kind": "map", "title": to, "url": _search_link(to)}])
    links = _app_links(goal, by)
    app = wanted if wanted in links else "네이버 지도"
    here = position.get()
    straight = f"직선으로 {far(distance(here, (goal['lat'], goal['lon'])))}야. " if here else ""
    return Answer(
        say=f"{josa(goal['name'], '은', '는')} {straight}{josa(app, '으로', '로')} 안내할게."
        if straight
        else f"{goal['name']}, {josa(app, '으로', '로')} 안내할게.",
        cards=[
            {
                "kind": "map",
                "title": f"{goal['name']} 가는 길",
                "detail": goal.get("address", ""),
                "url": _search_link(f"{goal['name']} {goal.get('address', '')}".strip()),
                "open": links[app],
                "links": [{"name": n, "url": u} for n, u in links.items()],
            }
        ],
    )
