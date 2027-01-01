"""테스트는 임시 폴더와 정해진 시각을 쓰고, 모델·목소리·인터넷·푸시를 실제로 부르지 않는다. 자료는 모두 지어낸 것이다"""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from deokbae import app as web_app
from deokbae import chat, config, llm, push, store, voice

NOW = datetime(2026, 12, 25, 19, 40)


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


@pytest.fixture(autouse=True)
def clock(tmp_path, monkeypatch):
    c = Clock()
    monkeypatch.setattr(store, "now", c)
    monkeypatch.setattr(config, "VAULT_DIR", tmp_path / "vault")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "BACKUP_DIR", tmp_path / "backup")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    for name in ("NGMG_URL", "NAVER_CLIENT_ID"):
        monkeypatch.delenv(name, raising=False)
    chat.forget_pending()

    async def no_network(*_, **__):
        raise AssertionError("테스트가 인터넷에 접속하려 했습니다")

    monkeypatch.setattr("httpx.AsyncClient.send", no_network)
    return c


@pytest.fixture
def sent(monkeypatch):
    """보낸 푸시를 모은다. 기기 한 대가 등록돼 있다"""
    out = []

    async def send(title, body, tag, url="/", actions=None):
        out.append({"title": title, "body": body, "tag": tag})
        return True

    monkeypatch.setattr(push, "send", send)
    monkeypatch.setattr(push, "devices", lambda: [{}])
    return out


@pytest.fixture
def model(monkeypatch):
    """차례로 내놓을 답을 정하는 가짜 모델. 글이면 그대로 말하고, (이름, 인자)면 도구를 부른다"""
    script, seen = [], []

    async def stream(messages, tools=None):
        seen.append({"messages": messages, "tools": tools})
        step = script.pop(0) if script else "네."
        if isinstance(step, str):
            for i in range(0, len(step), 5):
                yield {"text": step[i : i + 5]}
            yield {"calls": []}
        else:
            import json

            yield {"calls": [{"id": "c1", "name": step[0], "arguments": json.dumps(step[1], ensure_ascii=False)}]}

    async def ask(messages, max_tokens=400):
        seen.append({"messages": messages, "tools": None})
        return script.pop(0) if script else "[]"

    async def speak(text, name):
        return voice.speakable(text).encode()

    monkeypatch.setattr(llm, "stream", stream)
    monkeypatch.setattr(llm, "ask", ask)
    monkeypatch.setattr(voice, "speak", speak)
    script_and_seen = type("Model", (), {"script": script, "seen": seen})
    return script_and_seen


@pytest.fixture
def client():
    return TestClient(web_app.app, base_url="http://localhost:8790")


@pytest.fixture
def say(model):
    """한 번 말하고 나온 조각을 모은다"""

    async def run(text, spoken=False, image=""):
        events = [e async for e in chat.respond(text, spoken, image)]
        return type(
            "Said",
            (),
            {
                "events": events,
                "text": "".join(e["text"] for e in events if e["type"] == "delta"),
                "cards": [e["card"] for e in events if e["type"] == "card"],
                "audio": [e["text"] for e in events if e["type"] == "audio"],
                "memory": [e["card"]["text"] for e in events if e["type"] == "memory"],
            },
        )

    return run
