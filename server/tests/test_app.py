import base64
import json

import pytest

from deokbae import config, push, store, vault, voice
from deokbae.guard import allowed


@pytest.mark.parametrize(
    "host, origin, site, ok",
    [
        ("localhost:8790", None, None, True),
        ("127.0.0.1:8790", "http://127.0.0.1:8790", "same-origin", True),
        ("mac.tail1234.ts.net:8443", "https://mac.tail1234.ts.net:8443", "same-origin", True),
        ("evil.example:8790", None, None, False),
        ("evil.example:8790", "http://evil.example:8790", "same-origin", False),
        ("localhost:8790", "https://evil.example", "cross-site", False),
        ("localhost:8790", "null", None, False),
        # 그림 태그처럼 Origin 없이 다른 사이트가 부른 것
        ("localhost:8790", None, "cross-site", False),
        # 같은 Wi-Fi의 주소로는 열지 않는다
        ("192.168.0.10:8790", None, None, False),
    ],
)
def test_우리_화면의_요청만_받는다(host, origin, site, ok):
    assert allowed(host, origin, site) is ok


def test_다른_사이트는_API에_닿지_못하지만_링크로_화면을_여는_것은_된다(client):
    config.WEB_DIR.exists()
    evil = {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"}
    assert client.post("/api/todos", json={"text": "x"}, headers=evil).status_code == 403
    assert client.get("/api/messages", headers={"Host": "evil.example"}).status_code == 403
    opened = client.get("/", headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"})
    assert opened.status_code != 403
    assert client.get("/api/messages", headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"}).status_code == 403


def test_대화는_한_줄씩_흘러나온다(client, model):
    model.script.append("반가워. 오늘은 맑아.")
    lines = [json.loads(x) for x in client.post("/api/chat", json={"text": "안녕"}).text.splitlines()]
    assert [x["type"] for x in lines] == ["user", "delta", "delta", "done"]


def test_빈_말은_받지_않는다(client):
    assert client.post("/api/chat", json={"text": "  "}).status_code == 422
    assert client.post("/api/chat", json={"text": "x", "image": "javascript:alert(1)"}).status_code == 422


def test_부른_것이_아니면_들은_말을_돌려주지_않는다(client, monkeypatch):
    heard = []

    async def listen(audio):
        return heard.pop(0)

    monkeypatch.setattr(voice, "listen", listen)
    heard += ["옆 사람과 하는 비밀 이야기", "덕배형 내일 비 와?", "빙해동"]
    assert client.post("/api/listen?wake=true", content=b"x").json() == {"called": False, "text": ""}
    assert client.post("/api/listen?wake=true", content=b"x").json() == {"called": True, "text": "내일 비 와?"}
    client.post("/api/words", json={"text": "벵에돔"})
    assert client.post("/api/listen", content=b"x").json() == {"text": "벵에돔"}
    heard += ["석대형 내일 비 와?", "막내 형 생일 알려 줘"]
    assert client.post("/api/listen", content=b"x").json() == {"text": "덕배형, 내일 비 와?"}
    assert client.post("/api/listen", content=b"x").json() == {"text": "막내 형 생일 알려 줘"}


def test_소리가_아닌_것은_안내한다(client):
    r = client.post("/api/listen", content=b"not a wav")
    assert r.status_code == 422 and "소리 파일" in r.json()["detail"]


def test_틀렸다고_표시한_대화를_모은다(client, model):
    model.script.append("부산이야.")
    done = json.loads(client.post("/api/chat", json={"text": "수도가 어디야"}).text.splitlines()[-1])
    assert client.post("/api/feedback", json={"message_id": done["id"], "kind": "답", "correct": "서울"}).status_code == 200
    kept = store.feedback()[0]
    assert (kept["question"], kept["answer"], kept["correct"]) == ("수도가 어디야", "부산이야.", "서울")
    assert client.get("/api/messages").json()[-1]["wrong"] is True
    # 대화를 지우면 모은 것도 지운다
    client.delete(f"/api/messages/{done['id']}")
    assert store.feedback() == []


def test_지난_대화를_찾고_앞으로_더_읽는다(client):
    for n in range(50):
        store.add_message("user", f"말 {n}")
    page = client.get("/api/messages").json()
    assert (page[0]["text"], page[-1]["text"]) == ("말 10", "말 49")
    assert client.get("/api/messages", params={"before": page[0]["id"]}).json()[0]["text"] == "말 0"
    assert [m["text"] for m in client.get("/api/messages", params={"q": "말 4"}).json()][:2] == ["말 4", "말 40"]


def test_화면의_저장_단추로도_일정을_저장한다(client):
    args = {"name": "치과", "date": "2026-12-29", "time": "10:00", "repeat": "", "memo": ""}
    assert client.post("/api/confirm", json={"action": "event", "args": args}).json()["text"] == "치과, 저장했어."
    today = client.get("/api/today").json()
    assert (today["events"][0]["name"], today["events"][0]["left"], today["weather"]) == ("치과", "4일 뒤", None)
    line = today["events"][0]["line"]
    assert client.post("/api/remove/schedule", json={"line": line}).status_code == 200
    assert client.post("/api/remove/schedule", json={"line": line}).status_code == 409


def test_공유받은_글과_사진을_한_번만_저장한다(client):
    given = {
        "id": "share-0001",
        "text": "멋진 글",
        "url": "https://a.example/b",
        "images": ["data:image/png;base64," + base64.b64encode(b"png").decode()],
    }
    path = client.post("/api/share", json=given).json()["path"]
    assert client.post("/api/share", json=given).json() == {"ok": True}
    inbox = config.VAULT_DIR / "00_Inbox"
    body = (config.VAULT_DIR / path).read_text()
    assert (
        "멋진 글" in body and "출처: https://a.example/b" in body and len(list(inbox.glob("*.md"))) == len(list(inbox.glob("*.png"))) == 1
    )
    bad = {"id": "share-0002", "images": ["data:image/svg+xml;base64,AAAA"]}
    assert client.post("/api/share", json=bad).status_code == 422


def test_문서와_그림은_보관함_안의_것만_보인다(client):
    vault.new_note("고래 이야기")
    name = next((config.VAULT_DIR / "00_Inbox").glob("*.md")).name
    assert client.get("/api/doc", params={"path": f"00_Inbox/{name}"}).json()["text"].startswith("고래")
    for path in ("../../etc/passwd", "/etc/hosts", "00_Inbox"):
        assert client.get("/api/doc", params={"path": path}).status_code == 404
        assert client.get("/api/image", params={"path": path}).status_code == 404


def test_설정을_바꾸고_이상한_시각은_거절한다(client):
    assert client.put("/api/settings", json={"my_name": "유리", "briefing": "7:30", "evening": ""}).json()["briefing"] == "07:30"
    assert client.put("/api/settings", json={"briefing": "아침"}).status_code == 422
    assert client.get("/api/settings").json()["evening"] == ""


def test_푸시는_브라우저의_푸시_서비스만_등록한다(client):
    keys = {"p256dh": "a", "auth": "b"}
    assert client.post("/api/push", json={"endpoint": "https://fcm.googleapis.com/x", "keys": keys}).status_code == 200
    for bad in ("http://fcm.googleapis.com/x", "https://127.0.0.1/x", "https://fcm.googleapis.com.evil.example/x"):
        assert client.post("/api/push", json={"endpoint": bad, "keys": keys}).status_code == 422
    assert len(push.devices()) == 1
    assert (config.DATA_DIR / "push_keys.json").stat().st_mode & 0o077 == 0 if client.get("/api/push").json()["key"] else False
