"""출조 일정: NGMG-web의 일정을 읽기만 한다. 읽기 전용(게스트) 계정을 .env에 둔다"""

import os
from datetime import date, datetime, timedelta

import httpx

from .. import dates, store
from . import weather
from .registry import Answer, SkillError, josa, skill

FRESH = timedelta(minutes=10)
_token: dict[str, object] = {}


def ready() -> bool:
    return all(os.getenv(f"NGMG_{n}") for n in ("URL", "KEY", "EMAIL", "PASSWORD"))


async def _login(client: httpx.AsyncClient) -> str:
    if _token.get("until", 0) and store.now() < _token["until"]:  # type: ignore[operator]
        return str(_token["value"])
    response = await client.post(
        f"{os.environ['NGMG_URL']}/auth/v1/token",
        params={"grant_type": "password"},
        headers={"apikey": os.environ["NGMG_KEY"]},
        json={"email": os.environ["NGMG_EMAIL"], "password": os.environ["NGMG_PASSWORD"]},
    )
    response.raise_for_status()
    body = response.json()
    _token.update(value=body["access_token"], until=store.now() + timedelta(seconds=body["expires_in"] - 120))
    return str(body["access_token"])


async def upcoming(days: int = 60) -> tuple[list[dict], str]:
    """오늘부터의 출조 일정과 받은 시각. 받지 못하면 마지막으로 받은 것"""
    if not ready():
        return [], ""
    # 비밀번호를 암호화하지 않은 길로 보내지 않는다
    if not os.environ["NGMG_URL"].startswith("https://"):
        raise SkillError("출조 일정 주소(NGMG_URL)가 https가 아니라 연결하지 않았어.")
    today = store.now().date()
    saved = store.cached("trips")
    if not saved or store.now() - datetime.fromisoformat(saved[1]) > FRESH:
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                token = await _login(client)
                response = await client.get(
                    f"{os.environ['NGMG_URL']}/rest/v1/events",
                    headers={"apikey": os.environ["NGMG_KEY"], "Authorization": f"Bearer {token}"},
                    params={
                        "select": "id,date,end_date,start_time,end_time,title,memo,place:places(name,latitude,longitude)",
                        "date": f"gte.{today - timedelta(days=7)}",
                        "order": "date",
                        "limit": "50",
                    },
                )
                response.raise_for_status()
                store.cache("trips", response.json())
                saved = store.cached("trips")
        except (httpx.HTTPError, ValueError, KeyError) as e:
            if not saved:
                raise SkillError("지금은 출조 일정을 받을 수 없어.") from e
    rows, at = saved  # type: ignore[misc]
    found = []
    for r in rows:
        start, end = date.fromisoformat(r["date"]), date.fromisoformat(r.get("end_date") or r["date"])
        if end < today or start > today + timedelta(days=days):
            continue
        place = r.get("place") or {}
        found.append(
            {
                "name": r.get("title") or "출조",
                "date": start.isoformat(),
                "time": (r.get("start_time") or "")[:5],
                "place": place.get("name") or "",
                "lat": place.get("latitude"),
                "lon": place.get("longitude"),
                "when": dates.spoken(start, today),
                "left": dates.left(start, today),
            }
        )
    return found, at


@skill("다음 출조(낚시) 일정을 찾는다. 날짜·시각·장소와 그곳의 날씨를 답한다")
async def find_trips() -> Answer:
    if not ready():
        raise SkillError("출조 일정이 아직 연결되지 않았어.")
    trips, at = await upcoming()
    if not trips:
        return Answer(say="잡힌 출조 일정이 없어.")
    first, today = trips[0], store.now().date()
    where = f" {first['place']}" if first["place"] else ""
    say = f"다음 출조는 {first['when']} {dates.spoken_time(first['time'])}{where}, {josa(first['name'], '이야', '야')}."
    cards = [{"kind": "trips", "title": "출조 일정", "items": trips[:10], "at": at}]
    on = date.fromisoformat(first["date"])
    if first["lat"] is not None and 0 <= (on - today).days <= 9:
        try:
            # 포인트의 정확한 좌표를 밖으로 보내지 않게 약 1km로 줄인다
            data, got = await weather.forecast(round(first["lat"], 2), round(first["lon"], 2))
            found = weather.summary(data, on)
            if found:
                say += " " + weather.sentence(found, "그곳", today)
                cards.append(weather.card(found, first["place"] or "출조지", got))
        except SkillError:
            say += " 날씨는 지금 받을 수 없어."
    return Answer(say=" ".join(say.split()), cards=cards)
