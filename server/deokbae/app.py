"""서버: 화면과 API. 이 맥 안에서만 열고 Tailscale Serve로 내 기기에만 보인다"""

import asyncio
import base64
import json
import logging
import mimetypes
import re
import threading
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import __version__, alarms, backup, briefing, chat, config, jobs, llm, push, store, vault, voice, words
from .guard import SameSiteOnly
from .skills import SkillError, docs, health, memory, money, reminders, schedule, todos, trips, weather
from .skills.registry import clock, day

log = logging.getLogger("deokbae")
MAX_AUDIO = 8_000_000
MAX_IMAGE = 12_000_000
IMAGES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    running = asyncio.create_task(jobs.loop())
    # 첫 대답이 늦지 않게 목소리 모델을 미리 올린다
    warming = asyncio.create_task(voice.talker.warm()) if store.settings()["voice"] == voice.DEOKBAE else None
    yield
    running.cancel()
    if warming:
        warming.cancel()
    voice.talker.close()


app = FastAPI(title="AI 덕배", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(SameSiteOnly)


@app.exception_handler(SkillError)
@app.exception_handler(voice.VoiceError)
async def _told(_: Request, e: Exception):
    return Response(json.dumps({"detail": str(e)}, ensure_ascii=False), 422, media_type="application/json")


async def _body(request: Request, limit: int) -> bytes:
    """큰 것을 다 받기 전에 멈춘다"""
    data = b""
    async for part in request.stream():
        data += part
        if len(data) > limit:
            raise HTTPException(413, "파일이 너무 커.")
    return data


# --- 대화


@app.post("/api/listen")
async def listen(request: Request, wake: bool = False):
    text = await voice.listen(await _body(request, MAX_AUDIO))
    if wake:
        # 부른 것이 아니면 들은 말을 돌려주지도 남기지도 않는다
        rest = words.wake(text)
        return {"called": rest is not None, "text": words.fix(rest, vault.words()) if rest else ""}
    # 단추를 누르고 한 말이라 엿들을 걱정이 없으므로, '석대형'처럼 더 다르게 적혀도 부르는 말로 본다
    if rest := words.wake(text, 2):
        text = f"{words.WAKE}, {rest}"
    return {"text": words.fix(text, vault.words())}


class Ask(BaseModel):
    text: str = Field("", max_length=4000)
    spoken: bool = False
    image: str = Field("", max_length=MAX_IMAGE * 4 // 3 + 100)
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    # 화면에 마지막으로 보인 확인 카드
    card: str = Field("", max_length=64)


@app.post("/api/chat")
async def talk(ask: Ask):
    if ask.image and not re.match(
        r"data:image/(jpeg|png|webp|gif);base64,[A-Za-z0-9+/=]+$", ask.image[:200] + "=" if len(ask.image) > 200 else ask.image
    ):
        raise HTTPException(422, "사진을 읽지 못했어.")
    if not ask.text.strip() and not ask.image:
        raise HTTPException(422, "할 말을 적어 줘.")

    where = (ask.lat, ask.lon) if ask.lat is not None and ask.lon is not None else None

    async def lines():
        async for event in chat.respond(ask.text, ask.spoken, ask.image, where, ask.card):
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


class Confirm(BaseModel):
    action: Literal["event", "anniversary", "remove"]
    args: dict[str, str]
    id: str = Field("", max_length=64)


@app.post("/api/confirm")
async def confirm(given: Confirm):
    """화면의 '저장' 단추. 말로 '응'이라고 한 것과 같다"""
    chat.forget_pending()
    answer = await chat.once(given.id, given.action, given.args)
    text = answer.say or await chat.write_up(answer.data)
    message_id = store.add_message("assistant", text, cards=answer.cards)
    return {"id": message_id, "text": text, "cards": answer.cards}


@app.get("/api/messages")
def messages(before: int = 0, q: str = ""):
    return store.messages(before, q[:100])


@app.delete("/api/messages/{message_id}")
def delete_message(message_id: int):
    if not store.delete_message(message_id):
        raise HTTPException(404, "이미 지운 대화야.")
    return {"ok": True}


class Wrong(BaseModel):
    message_id: int
    kind: Literal["받아쓰기", "답", "자료"]
    correct: str = Field("", max_length=1000)


@app.post("/api/feedback")
def feedback(given: Wrong):
    if not store.add_feedback(given.message_id, given.kind, given.correct):
        raise HTTPException(404, "그 답을 찾지 못했어.")
    return {"ok": True}


# --- 오늘 한 줄과 목록


@app.get("/api/today")
async def today():
    now = store.now().date()
    events, bad = schedule.between(now, now + timedelta(days=400))
    try:
        sky = await weather.home(now)
    except SkillError:
        sky = None
    try:
        fishing, _ = await trips.upcoming()
    except SkillError:
        fishing = []
    place = (weather.spot() or {}).get("place", "")
    return {
        "events": [schedule.view(e, now) for e in events if (e["date"] - now).days <= 60 or e["yearly"]][:60],
        "bad_lines": bad,
        "todos": todos.everything()[-200:],
        "reminders": reminders.card(reminders.pending())["items"],
        "trips": fishing[:10],
        "weather": weather.card(sky[0], place, sky[1]) if sky else None,
    }


@app.get("/api/alarms")
async def get_alarms():
    """휴대폰 앱이 받아 가서 미리 맞춰 둔다"""
    store.save_settings({"phone_seen": store.stamp()})
    return {"alarms": await alarms.planned(), "locked": store.settings()["locked"]}


class Here(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


@app.post("/api/here")
def set_here(given: Here):
    """앱을 쓸 때의 위치. 약 1km로 줄여 마지막 것만 둔다"""
    store.save_settings({"here": [round(given.lat, 2), round(given.lon, 2)], "here_at": store.stamp()})
    return {"ok": True}


class Read(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@app.post("/api/read")
async def read_aloud(given: Read):
    async def lines():
        async for event in chat.read_aloud(given.text):
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})


@app.get("/api/records")
def records(month: str = ""):
    """기억, 이번 달 가계부, 최근 건강 기록"""
    month = month if re.fullmatch(r"\d{4}-\d{2}", month) else store.stamp()[:7]
    return {
        "memory": [{**m, "name": m["topic"]} for m in reversed(memory.everything())],
        "money": money.card(month, money.entries(month), f"{int(month[5:])}월 가계부"),
        "health": health.card(health.entries(), "최근 건강 기록"),
    }


@app.get("/api/models")
async def models():
    return {"models": await llm.models(), "now": llm.model()}


@app.get("/api/briefing/{name}")
async def make_briefing(name: Literal["briefing", "evening", "fishing"]):
    return await {"briefing": briefing.morning, "evening": briefing.evening, "fishing": briefing.fishing}[name]()


class NewEvent(BaseModel):
    action: Literal["event", "anniversary"]
    args: dict[str, str]


@app.post("/api/schedule")
def add_schedule(given: NewEvent):
    return {"name": schedule.save(given.action, given.args)}


class Line(BaseModel):
    line: str = Field(max_length=2000)


REMOVERS = {"schedule": schedule.remove, "todos": todos.remove, "money": money.remove, "health": health.remove, "memory": memory.remove}


@app.post("/api/remove/{kind}")
def remove(kind: Literal["schedule", "todos", "money", "health", "memory"], given: Line):
    if not REMOVERS[kind](given.line):
        raise HTTPException(409, "그 사이 바뀌었거나 지워졌어. 새로 고쳐 줘.")
    return {"ok": True}


class NewTodo(BaseModel):
    text: str = Field(min_length=1, max_length=200)
    due: str = ""


@app.post("/api/todos")
def add_todo(given: NewTodo):
    if not given.text.strip():
        raise HTTPException(422, "할 일을 적어 줘.")
    return {"text": todos.add(given.text, day(given.due, "기한").isoformat() if given.due else "")}


class MarkTodo(Line):
    done: bool | None = None
    postpone: str = ""


@app.post("/api/todos/mark")
def mark_todo(given: MarkTodo):
    ok = todos.postpone(given.line, day(given.postpone)) if given.postpone else todos.mark(given.line, bool(given.done))
    if not ok:
        raise HTTPException(409, "그 사이 바뀌었거나 지워졌어. 새로 고쳐 줘.")
    return {"ok": True}


@app.post("/api/reminders/{reminder_id}/{action}")
def change_reminder(reminder_id: int, action: Literal["snooze", "done", "remove"]):
    if action == "snooze":
        ok = reminders.snooze(reminder_id)
    elif action == "remove":
        ok = reminders.remove(reminder_id)
    else:
        ok = True  # 보낸 알림은 이미 끝났거나 다음 차례로 넘어갔다
    if not ok:
        raise HTTPException(404, "이미 지운 알림이야.")
    return {"ok": True}


# --- 문서


@app.get("/api/doc")
def document(path: str):
    found = vault.inside(path)
    if not found or found.suffix != ".md":
        raise HTTPException(404, "문서를 찾지 못했어.")
    text = found.read_text(encoding="utf-8", errors="replace")
    return {"title": found.stem, "text": re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S).strip(), "images": docs.images(path, text)}


@app.get("/api/image")
def image(path: str):
    found = vault.inside(path)
    kind = mimetypes.guess_type(path)[0]
    # SVG는 스크립트를 담을 수 있어 보이지 않는다
    if not found or kind not in IMAGES:
        raise HTTPException(404, "사진을 찾지 못했어.")
    return FileResponse(found, media_type=kind, headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


class Share(BaseModel):
    """다른 앱에서 공유한 것, 연결이 끊겼을 때 적어 둔 메모. id가 같으면 한 번만 저장한다"""

    id: str = Field(min_length=8, max_length=64, pattern=r"^[\w-]+$")
    kind: Literal["memo", "todo"] = "memo"
    text: str = Field("", max_length=20000)
    url: str = Field("", max_length=2000)
    images: list[str] = Field([], max_length=5)


_sharing = threading.Lock()


@app.post("/api/share")
def share(given: Share):
    # 같은 것을 동시에 두 번 보내도 한 번만 저장한다
    with _sharing:
        return _share(given)


def _share(given: Share):
    key = f"share:{given.id}"
    if jobs.was_sent(key):
        return {"ok": True}
    pictures = []
    for one in given.images:
        m = re.fullmatch(r"data:([\w/+.-]+);base64,([A-Za-z0-9+/=]+)", one)
        if not m or m[1] not in IMAGES or len(m[2]) > MAX_IMAGE * 4 // 3:
            raise HTTPException(422, "저장할 수 없는 사진이야.")
        pictures.append((IMAGES[m[1]], base64.b64decode(m[2])))
    text = given.text.strip()
    if not (text or given.url or pictures):
        raise HTTPException(422, "저장할 내용이 없어.")
    if given.kind == "todo":
        if not (text or given.url):
            raise HTTPException(422, "할 일을 적어 줘.")
        todos.add(text or given.url)
        jobs.mark(key)
        return {"ok": True}
    names = []
    for n, (suffix, raw) in enumerate(pictures, 1):
        name = f"{store.now():%Y-%m-%d %H%M} {given.id[:8]}-{n}.{suffix}"
        target = config.VAULT_DIR / "00_Inbox" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        names.append(name)
    url = given.url if re.match(r"https?://", given.url) else ""
    path = vault.new_note(text or ("공유한 링크" if url else "공유한 사진"), url, names)
    jobs.mark(key)
    return {"ok": True, "path": str(path.relative_to(config.VAULT_DIR))}


# --- 설정과 상태


@app.get("/api/status")
async def status():
    state = await llm.loaded()
    if state == "cold":
        llm.wake()
    return {"version": __version__, "model": state, "backup": backup.last(), "devices": len(push.devices()), "trips": trips.ready()}


class Settings(BaseModel):
    my_name: str | None = Field(None, max_length=20)
    tone: str | None = Field(None, max_length=60)
    voice: Literal["Deokbae", "Reed", "Eddy", "Rocko", "Grandpa", "Yuna"] | None = None
    mute: bool | None = None
    briefing: str | None = None
    evening: str | None = None
    private_push: bool | None = None
    place: str | None = Field(None, max_length=40)
    wake: bool | None = None
    leave: bool | None = None
    locked: bool | None = None
    navi: Literal["네이버 지도", "티맵", "카카오맵"] | None = None
    model: str | None = Field(None, max_length=200)


@app.get("/api/settings")
def get_settings():
    s = store.settings()
    return {k: s[k] for k in Settings.model_fields}


@app.put("/api/settings")
async def put_settings(given: Settings):
    values = given.model_dump(exclude_none=True)
    for name in ("briefing", "evening"):
        if name in values:
            values[name] = clock(values[name])
    for name in ("my_name", "tone"):
        if name in values:
            values[name] = vault.cell(values[name])
    if not values.get("tone", "x"):
        values["tone"] = store.DEFAULTS["tone"]
    if "place" in values and values["place"].strip() != store.settings()["place"]:
        values |= await weather.locate(values["place"].strip()) if values["place"].strip() else {"place": "", "lat": None, "lon": None}
    if values.get("model") and values["model"] not in await llm.models():
        raise HTTPException(422, "LM Studio에 없는 모델이야.")
    store.save_settings(values)
    return get_settings()


@app.get("/api/voice")
async def sample(name: Literal["Deokbae", "Reed", "Eddy", "Rocko", "Grandpa", "Yuna"]):
    return Response(await voice.speak("나 덕배야. 오늘도 잘해 보자.", name), media_type="audio/wav")


@app.post("/api/words")
def add_word(given: NewTodo):
    """받아쓴 글을 고쳤을 때 낱말 목록에 더한다. due 자리에는 쓰지 않는다"""
    word = re.sub(r"[()\s]+", " ", given.text).strip()
    if len(word) > 20 or word in vault.words():
        return {"ok": True}
    vault.append_under(vault.area("낱말"), "그 밖", f"- {word}", [*vault.header("Area", "개인/낱말"), "# 낱말"])
    return {"ok": True}


@app.get("/api/push")
def push_key():
    return {"key": push.keys()["public"]}


@app.post("/api/push")
def push_subscribe(subscription: dict):
    if not push.subscribe(subscription):
        raise HTTPException(422, "이 기기의 알림을 등록하지 못했어.")
    return {"ok": True}


@app.post("/api/push/test")
async def push_test():
    if not await push.send("알림이 켜졌어", "이렇게 알려 줄게.", "test"):
        raise HTTPException(502, "알림을 보내지 못했어. 잠시 뒤 다시 해 줘.")
    return {"ok": True}


@app.post("/api/push/off")
def push_off(given: dict):
    push.unsubscribe(str(given.get("endpoint") or ""))
    return {"ok": True}


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "DELETE"])
def unknown(rest: str):
    raise HTTPException(404, "없는 주소야.")


# --- 화면

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; media-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "microphone=(self), camera=(self), geolocation=(self)",
}


@app.get("/{path:path}")
def screen(path: str):
    root = config.WEB_DIR.resolve()
    target = (root / path).resolve()
    if not path or not target.is_relative_to(root) or not target.is_file():
        target = root / "index.html"
        if path.startswith("assets/") or not target.is_file():
            raise HTTPException(404, "화면이 아직 없어. `./scripts/deokbae setup`을 실행해 줘.")
    # 이름에 해시가 붙은 파일만 오래 둔다
    keep = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
    return FileResponse(target, headers={**HEADERS, "Cache-Control": keep})
