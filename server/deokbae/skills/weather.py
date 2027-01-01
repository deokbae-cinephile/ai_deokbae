"""날씨 (Open-Meteo, 가입 없이 씀). 밖으로 나가는 것은 시·군·구 대표 좌표와, 사용자가 말한 장소 이름뿐이다"""

from datetime import date, datetime, timedelta

import httpx

from .. import dates, store
from .registry import Answer, SkillError, day, skill

CODES = {
    0: "맑음",
    1: "대체로 맑음",
    2: "구름 조금",
    3: "흐림",
    45: "안개",
    48: "안개",
    51: "이슬비",
    53: "이슬비",
    55: "이슬비",
    56: "어는 비",
    57: "어는 비",
    61: "비",
    63: "비",
    65: "강한 비",
    66: "어는 비",
    67: "어는 비",
    71: "눈",
    73: "눈",
    75: "많은 눈",
    77: "싸락눈",
    80: "소나기",
    81: "소나기",
    82: "강한 소나기",
    85: "눈",
    86: "많은 눈",
    95: "천둥번개",
    96: "우박",
    99: "우박",
}
DAILY = "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max"
HOURLY = "temperature_2m,precipitation_probability,weather_code,wind_speed_10m"
FRESH = timedelta(minutes=30)


async def _get(url: str, params: dict) -> dict:
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        return response.json()


async def locate(name: str) -> dict:
    """장소 이름 → 좌표. 소수 둘째 자리(약 1km)까지만 쓴다"""
    try:
        found = (
            await _get("https://geocoding-api.open-meteo.com/v1/search", {"name": name, "count": 5, "language": "ko", "format": "json"})
        ).get("results")
    except (httpx.HTTPError, ValueError) as e:
        raise SkillError("지금은 장소를 찾을 수 없어.") from e
    if not found:
        raise SkillError(f"{name}의 위치를 찾지 못했어. 시나 군 이름으로 말해 줘.")
    # 같은 이름이면 한국을 먼저 본다
    best = next((f for f in found if f.get("country_code") == "KR"), found[0])
    return {"place": best["name"], "lat": round(best["latitude"], 2), "lon": round(best["longitude"], 2)}


async def forecast(lat: float, lon: float) -> tuple[dict, str]:
    """(예보, 받은 시각). 받지 못하면 마지막으로 받은 것을 쓴다"""
    name = f"weather:{lat:.2f},{lon:.2f}"
    saved = store.cached(name)
    if saved and store.now() - datetime.fromisoformat(saved[1]) < FRESH:
        return saved
    try:
        data = await _get(
            "https://api.open-meteo.com/v1/forecast",
            {
                "latitude": lat,
                "longitude": lon,
                "timezone": "Asia/Seoul",
                "forecast_days": 10,
                "daily": DAILY,
                "hourly": HOURLY,
                "wind_speed_unit": "ms",
            },
        )
        store.cache(name, data)
        return data, store.stamp()
    except (httpx.HTTPError, ValueError) as e:
        if saved:
            return saved
        raise SkillError("지금은 날씨를 받을 수 없어.") from e


def summary(data: dict, on: date) -> dict | None:
    """하루 예보를 화면에 보일 모양으로"""
    daily, hourly = data["daily"], data["hourly"]
    if on.isoformat() not in daily["time"]:
        return None
    i = daily["time"].index(on.isoformat())
    hours = [
        {
            "hour": int(t[11:13]),
            "temp": round(hourly["temperature_2m"][n]),
            "rain": hourly["precipitation_probability"][n] or 0,
            "sky": CODES.get(hourly["weather_code"][n], ""),
            "wind": round(hourly["wind_speed_10m"][n]),
        }
        for n, t in enumerate(hourly["time"])
        if t[:10] == on.isoformat() and int(t[11:13]) % 3 == 0
    ]
    return {
        "date": on.isoformat(),
        "sky": CODES.get(daily["weather_code"][i], "알 수 없음"),
        "high": round(daily["temperature_2m_max"][i]),
        "low": round(daily["temperature_2m_min"][i]),
        "rain": daily["precipitation_probability_max"][i] or 0,
        "wind": round(daily["wind_speed_10m_max"][i]),
        "hours": hours,
    }


def sentence(w: dict, place: str, today: date) -> str:
    when = dates.spoken(date.fromisoformat(w["date"]), today)
    wind = f" 바람은 초속 {w['wind']}미터까지 불어." if w["wind"] >= 8 else ""
    return f"{when} {place} 날씨는 {w['sky']}, {w['low']}도에서 {w['high']}도야. 비 올 확률은 {w['rain']}퍼센트야.{wind}"


def card(w: dict, place: str, at: str) -> dict:
    return {"kind": "weather", "title": f"{place} 날씨", **w, "at": at}


async def waves(lat: float, lon: float, on: date) -> float | None:
    """그날 가장 높은 파도(m). 바다가 아니거나 받지 못하면 None"""
    name = f"waves:{lat:.2f},{lon:.2f}"
    saved = store.cached(name)
    if not saved or store.now() - datetime.fromisoformat(saved[1]) > FRESH:
        try:
            params = {"latitude": lat, "longitude": lon, "timezone": "Asia/Seoul", "forecast_days": 8, "daily": "wave_height_max"}
            store.cache(name, await _get("https://marine-api.open-meteo.com/v1/marine", params))
            saved = store.cached(name)
        except httpx.HTTPError, ValueError:
            return None
    daily = (saved[0] if saved else {}).get("daily", {})
    return dict(zip(daily.get("time", []), daily.get("wave_height_max", []), strict=False)).get(on.isoformat())


def spot() -> dict | None:
    """날씨를 볼 곳: 앱을 쓸 때의 마지막 위치. 기본 지역에서 멀지 않거나 위치를 모르면 기본 지역"""
    s = store.settings()
    base = {"place": s["place"], "lat": s["lat"], "lon": s["lon"]} if s["lat"] is not None else None
    here = s["here"]
    if here and (not base or abs(here[0] - base["lat"]) > 0.15 or abs(here[1] - base["lon"]) > 0.15):
        return {"place": "지금 있는 곳", "lat": here[0], "lon": here[1]}
    return base


async def home(on: date) -> tuple[dict, str] | None:
    """지금 있는 곳(없으면 기본 지역)의 날씨. 둘 다 모르면 None"""
    where = spot()
    if not where:
        return None
    data, at = await forecast(where["lat"], where["lon"])
    found = summary(data, on)
    return (found, at) if found else None


@skill("날씨(비, 기온, 바람)를 본다", (), date="날짜 YYYY-MM-DD(오늘이면 비움)", place="사용자가 말한 장소(말하지 않았으면 비움)")
async def get_weather(date: str = "", place: str = "") -> Answer:
    today = store.now().date()
    on = day(date) if date else today
    if not 0 <= (on - today).days <= 9:
        raise SkillError("날씨는 오늘부터 열흘까지만 볼 수 있어.")
    base = spot()
    if place and (not base or place not in (base["place"] or "")):
        where = await locate(place)
    elif base:
        where = base
    else:
        raise SkillError("어느 지역인지 말해 줘. 설정에서 기본 지역을 정해 둘 수도 있어.")
    data, at = await forecast(where["lat"], where["lon"])
    found = summary(data, on)
    if not found:
        raise SkillError("그날 날씨는 아직 나오지 않았어.")
    return Answer(say=sentence(found, where["place"], today), cards=[card(found, where["place"], at)])
