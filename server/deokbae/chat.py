"""대화 한 번: 듣고, 필요한 일을 하고, 글·소리·자료로 답한다"""

import asyncio
import base64
import json
import re
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta

from . import dates, llm, manner, skills, store, vault, voice, words
from .skills import memory, places, schedule

ROUNDS = 3
_YES = re.compile(r"(응|네|예|어|그래|맞아|맞아요|좋아|좋아요|ㅇㅇ|오케이|확인|저장|등록|해줘|해주세요|부탁해)+")
_NO = re.compile(r"(아니|아니야|아니요|아뇨|취소|취소해|취소해줘|하지마|됐어|틀렸어)+")
_pending: dict | None = None


def system() -> str:
    """바뀌지 않는 지시. 모델은 앞부분이 같으면 다시 읽지 않으므로, 때마다 달라지는 것은 context()에 둔다"""
    s = store.settings()
    return "\n".join(
        (
            f"너는 개인 비서 'AI 덕배'다. 말투는 {s['tone']}. 표준어 반말로만 말하고 '~요'나 '~습니다'를 쓰지 않는다.",
            "사용자는 너를 '형'이나 '덕배형'이라고 부른다. '우리 형'처럼 가족을 말하는 것과 구별한다.",
            "너는 사용자를 어떤 말로도 부르지 않는다. 이름, '너', '야', '동생' 같은 말 없이 주어를 빼고 말한다. 예: '내일 오후 3시에 치과 있어.'",
            "한글로만 쓰고 한자나 외국어를 섞지 않는다. 표, 제목, 굵은 글씨, 이모지를 쓰지 않는다.",
            "일정·할 일·알림·날씨·기록을 묻거나 부탁하면 다른 말 없이 바로 도구를 쓴다. 도구를 쓰지 않고 했다고 말하지 않는다.",
            "인사나 잡담에는 도구를 쓰지 않는다.",
            "사용자가 적어 둔 것이나 개인적인 일을 물으면 문서에서 찾는다. 모르면 모른다고 말하고 지어내지 않는다. 오늘 소식이나 확실하지 않은 사실은 묻지 말고 바로 인터넷에서 찾는다.",
            "의학 진단이나 처방을 하지 않는다.",
        )
    )


def context(spoken: bool) -> str:
    """때마다 달라지는 것: 시각, 기억, 낱말, 답의 길이"""
    now = store.now()
    known = "; ".join(m["text"] for m in memory.everything()[-40:])
    names = ", ".join(list(vault.words())[:60])
    return "\n".join(
        x
        for x in (
            f"[지금: {now:%Y-%m-%d} {dates.WEEKDAYS[now.weekday()]}요일 {now:%H:%M}]",
            f"[사용자에 대해 아는 것: {known}]" if known else "",
            f"[자주 쓰는 이름. 잘못 받아썼을 수 있으니 비슷하면 이것으로 본다: {names}]" if names else "",
            "[소리로 읽을 답이다. 두 문장 안으로 요점만 말한다]" if spoken else "[세 문장 안으로 짧게. 자세히 물으면 더 길게 답해도 된다]",
        )
        if x
    )


def _recent() -> list[dict]:
    """이어지는 대화만 넣는다 (두 시간 안, 마지막 10개)"""
    since = store.now() - timedelta(hours=2)
    return [
        {"role": m["role"], "content": m["text"]}
        for m in store.messages(limit=10)
        if datetime.fromisoformat(m["created"]) > since and m["text"]
    ]


class Speaker:
    """문장이 끝나는 대로 소리를 만들고, 차례대로 내보낸다"""

    def __init__(self, on: bool, name: str):
        self.on, self.name, self.buffer, self.tasks = on, name, "", []

    def feed(self, text: str) -> None:
        self.buffer += text
        while m := manner.END.search(self.buffer):
            # 조각이 문장 부호에서 끊겼으면 뒤가 더 올 수 있어 기다린다
            if m.end() == len(self.buffer) and "\n" not in m[0]:
                break
            self._say(self.buffer[: m.end()])
            self.buffer = self.buffer[m.end() :]

    def finish(self) -> None:
        self._say(self.buffer)
        self.buffer = ""

    def _say(self, sentence: str) -> None:
        if self.on and sentence.strip():
            self.tasks.append((sentence.strip(), asyncio.create_task(voice.speak(sentence, self.name))))

    async def ready(self, wait: bool = False) -> AsyncIterator[dict]:
        while self.tasks and (wait or self.tasks[0][1].done()):
            sentence, task = self.tasks.pop(0)
            try:
                audio = await task
            except voice.VoiceError as e:
                self.on = False
                yield {"type": "notice", "text": str(e)}
                continue
            if audio:
                yield {"type": "audio", "text": voice.speakable(sentence), "wav": base64.b64encode(audio).decode()}

    def stop(self) -> None:
        for _, task in self.tasks:
            task.cancel()


async def confirm(action: str, args: dict) -> skills.Answer:
    """확인받은 일을 한다"""
    if action == "remove":
        return skills.Answer(say="지웠어." if schedule.remove(str(args.get("line") or "")) else "이미 바뀌었거나 없는 일정이야.")
    name = schedule.save(action, args)
    today = store.now().date()
    events = [e for e in schedule.between(today, today + timedelta(days=400))[0] if e["name"] == name][:1]
    return skills.Answer(say=f"{name}, 저장했어.", cards=[schedule.card(events, "저장한 일정")] if events else [])


_confirmed: dict[str, skills.Answer] = {}
_confirming = asyncio.Lock()


async def once(card_id: str, action: str, args: dict) -> skills.Answer:
    """같은 카드는 단추를 두 번 누르거나 다시 보내도 한 번만 한다"""
    async with _confirming:
        if card_id not in _confirmed:
            done = await confirm(action, args)
            if not card_id:
                return done
            _confirmed[card_id] = done
            if len(_confirmed) > 50:
                del _confirmed[next(iter(_confirmed))]
        return _confirmed[card_id]


def forget_pending() -> None:
    global _pending
    _pending = None


async def write_up(data: str) -> str:
    """찾은 자료로 짧은 답을 쓴다"""
    said = await llm.ask([{"role": "system", "content": system()}, {"role": "user", "content": f"{context(False)}\n\n{data}"}])
    talking = manner.Filter()
    return (talking.feed(said) + talking.finish()).strip()


def _short(text: str) -> str:
    return re.sub(r"[\s.,!?~]", "", manner.without_call(text))


async def respond(
    text: str, spoken: bool = False, image: str = "", where: tuple[float, float] | None = None, card_id: str = ""
) -> AsyncIterator[dict]:
    """대답을 조각으로 낸다: user, delta, card, audio, notice, done, memory"""
    global _pending
    text = words.fix(text.strip(), vault.words()) if spoken else text.strip()
    history = _recent()
    user_id = store.add_message("user", text, spoken, [{"kind": "photo", "title": "보낸 사진"}] if image else [])
    yield {"type": "user", "id": user_id, "text": text}

    settings = store.settings()
    speaker = Speaker(spoken and not settings["mute"], settings["voice"])
    said, cards = "", []
    talking = manner.Filter()
    waiting, _pending = _pending, None
    # 다른 화면에서 물은 것을 이 화면의 "응"으로 확정하지 않는다
    if waiting and card_id and waiting["id"] != card_id:
        waiting = None
    # 약 100m로 줄여, 정확한 위치를 밖으로 보내지 않는다
    places.position.set((round(where[0], 3), round(where[1], 3)) if where else None)
    if where:
        store.save_settings({"here": [round(where[0], 2), round(where[1], 2)], "here_at": store.stamp()})

    async def answer(result: skills.Answer) -> AsyncIterator[dict]:
        nonlocal said
        global _pending
        for card in result.cards:
            if card["kind"] == "confirm":
                card["id"] = uuid.uuid4().hex
                _pending = card
            kept = card.pop("kept_url", "")
            cards.append({**card, "url": kept} if kept else card)
            yield {"type": "card", "card": card}
        if result.say:
            piece = (" " if said else "") + result.say
            said += piece
            speaker.feed(piece)
            yield {"type": "delta", "text": piece}

    try:
        chain: list[dict] = [{"role": "system", "content": system()}, *history]
        done = False
        if waiting and _NO.fullmatch(_short(text)):
            async for event in answer(skills.Answer(say="취소했어.")):
                yield event
            done = True
        elif waiting and _YES.fullmatch(_short(text)):
            result = await once(waiting["id"], waiting["action"], waiting["args"])
            async for event in answer(result):
                yield event
            if result.data:
                chain.append({"role": "user", "content": f"{waiting['args'].get('query', '')} 검색 결과를 알려 줘.\n\n{result.data}"})
            else:
                done = True
        else:
            asked = f"{context(spoken)}\n\n{manner.without_call(text) or '이 사진을 설명해 줘.'}"
            picture = [{"type": "text", "text": asked}, {"type": "image_url", "image_url": {"url": image}}]
            chain.append({"role": "user", "content": picture if image else asked})

        for round_ in range(ROUNDS if not done else 0):
            calls = []
            # 마지막에는 도구 없이 답을 쓰게 한다
            async for part in llm.stream(chain, skills.specs() if round_ < ROUNDS - 1 and not (waiting and done) else None):
                piece = talking.feed(part["text"]) if "text" in part else talking.finish()
                if piece := piece if said else piece.lstrip():
                    said += piece
                    speaker.feed(piece)
                    yield {"type": "delta", "text": piece}
                if "calls" in part:
                    calls = part["calls"]
                async for event in speaker.ready():
                    yield event
            if not calls:
                break
            chain.append(
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": c["id"] or f"call{n}",
                            "type": "function",
                            "function": {"name": c["name"], "arguments": c["arguments"] or "{}"},
                        }
                        for n, c in enumerate(calls)
                    ],
                }
            )
            need_model = False
            for n, call in enumerate(calls[:5]):
                try:
                    result = await skills.run(call["name"], json.loads(call["arguments"] or "{}"))
                except json.JSONDecodeError:
                    result = skills.Answer(say="잘 알아듣지 못했어. 다시 말해 줘.")
                except skills.SkillError as e:
                    result = skills.Answer(say=str(e))
                async for event in answer(result):
                    yield event
                need_model = need_model or bool(result.data)
                chain.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"] or f"call{n}",
                        "content": result.data or f"이미 사용자에게 말함: {result.say}",
                    }
                )
            if not need_model:
                break
        if not said:
            async for event in answer(skills.Answer(say="뭐라고 답할지 모르겠어. 다시 말해 줘.")):
                yield event
    except (llm.LlmError, skills.SkillError) as e:
        async for event in answer(skills.Answer(say=(" " if said else "") + str(e))):
            yield event
    except asyncio.CancelledError, GeneratorExit:
        # 듣다가 멈춘 답도 보인 데까지 남긴다
        speaker.stop()
        store.add_message("assistant", said.strip() or "(멈춤)", spoken, cards)
        raise
    speaker.finish()
    message_id = store.add_message("assistant", said.strip(), spoken, cards)
    try:
        async for event in speaker.ready(wait=True):
            yield event
    finally:
        # 듣다가 나가면 아직 만들지 않은 소리는 그만 만든다
        speaker.stop()
    yield {"type": "done", "id": message_id}
    async for event in learn(text, said):
        yield event


async def read_aloud(text: str) -> AsyncIterator[dict]:
    """글을 덕배 목소리로 읽는다 (브리핑 듣기)"""
    speaker = Speaker(True, store.settings()["voice"])
    speaker.feed(text)
    speaker.finish()
    try:
        async for event in speaker.ready(wait=True):
            yield event
    finally:
        speaker.stop()


_FACT = re.compile(
    r"나[는도의]?\s|내[가]?\s|우리|저[는도의]?\s|제[가]?\s|좋아|싫어|못\s*먹|안\s*먹|안\s*마|끊었|다녀|살아|이사|샀|키우|알레르기"
)


async def learn(text: str, said: str) -> AsyncIterator[dict]:
    """대화에서 나중에 쓸모 있는 사실을 골라 기억한다. 자신에 대해 말한 것 같을 때만 모델을 쓴다"""
    if len(text) < 6 or not _FACT.search(text) or text.endswith("?") or memory.secret(text):
        return
    known = memory.everything()[-60:]
    listed = "\n".join(f"{i}. {m['text']}" for i, m in enumerate(known, 1)) or "(없음)"
    try:
        raw = await llm.ask(
            [
                {
                    "role": "system",
                    "content": "사용자의 말에서 오래 기억할 만한 사용자 자신에 대한 사실만 고른다. 취향, 가족·친구, 자주 가는 곳, 가진 물건, 생활 습관이 해당한다. "
                    "오늘만의 기분·일정·할 일·부탁·질문·추측은 고르지 않는다. 말하지 않은 것을 지어내지 않는다. 없으면 []를 낸다. "
                    '형식은 JSON 배열만: [{"topic":"취향|사람|장소|물건|생활","text":"짧은 사실 한 문장","replaces":바뀐 옛 기억의 번호 또는 0}]',
                },
                {"role": "user", "content": f"이미 아는 것:\n{listed}\n\n사용자의 말: {text}"},
            ],
            max_tokens=200,
        )
        found = json.loads(raw[raw.index("[") : raw.rindex("]") + 1])
    except llm.LlmError, ValueError:
        return
    for item in found[:3] if isinstance(found, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            continue
        n = item.get("replaces")
        old = known[n - 1]["line"] if isinstance(n, int) and 0 < n <= len(known) else ""
        if line := memory.add(item["text"], str(item.get("topic") or ""), old):
            yield {"type": "memory", "card": memory.card(line)}
