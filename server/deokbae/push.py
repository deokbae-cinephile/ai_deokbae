"""웹 푸시. 키는 처음 쓸 때 이 맥에서 만들고 data/에 본인만 읽게 둔다 (PixelCorp push.py를 바탕으로 함)"""

import asyncio
import base64
import json
import logging
import os
import threading
from datetime import timedelta
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException, webpush

from . import config, store

log = logging.getLogger("deokbae.push")
MAX_DEVICES = 10
# 앱을 열 때마다 다시 등록한다. 이만큼 소식이 없는 기기에는 보내지 않는다
DEVICE_DAYS = 60
# 브라우저의 푸시 서비스만 받는다: 서버가 아무 주소로나 요청을 보내지 않게
HOSTS = ("fcm.googleapis.com", "push.services.mozilla.com", "push.apple.com", "notify.windows.com")
_lock = threading.Lock()


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def keys() -> dict[str, str]:
    path = config.DATA_DIR / "push_keys.json"
    with _lock:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            pass
        key = ec.generate_private_key(ec.SECP256R1())
        point = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        made = {"private": _b64(key.private_numbers().private_value.to_bytes(32, "big")), "public": _b64(point)}
        config.DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump(made, f)
        return made


def _service(endpoint: object) -> bool:
    if not isinstance(endpoint, str) or len(endpoint) > 2000:
        return False
    try:
        url = urlsplit(endpoint)
        host, port = url.hostname or "", url.port
    except ValueError:
        return False
    return url.scheme == "https" and port in (None, 443) and any(host == h or host.endswith(f".{h}") for h in HOSTS)


def subscribe(subscription: dict) -> bool:
    given = subscription.get("keys")
    if not _service(subscription.get("endpoint")) or not isinstance(given, dict):
        return False
    p256dh, auth = given.get("p256dh"), given.get("auth")
    if not (isinstance(p256dh, str) and p256dh and isinstance(auth, str) and auth):
        return False
    with store.db() as con:
        con.execute("insert or replace into devices values (?, ?, ?, ?)", (subscription["endpoint"], p256dh, auth, store.stamp()))
        con.execute("delete from devices where endpoint not in (select endpoint from devices order by seen desc limit ?)", (MAX_DEVICES,))
    return True


def unsubscribe(endpoint: str) -> None:
    with store.db() as con:
        con.execute("delete from devices where endpoint = ?", (endpoint,))


def devices() -> list[dict]:
    since = (store.now() - timedelta(days=DEVICE_DAYS)).isoformat(timespec="seconds")
    with store.db() as con:
        return [dict(r) for r in con.execute("select * from devices where seen > ?", (since,))]


def _send(device: dict, payload: str) -> str:
    try:
        webpush(
            subscription_info={"endpoint": device["endpoint"], "keys": {"p256dh": device["p256dh"], "auth": device["auth"]}},
            data=payload,
            vapid_private_key=keys()["private"],
            vapid_claims={"sub": os.getenv("DEOKBAE_PUSH_CONTACT") or "mailto:admin@example.com"},
            # 알림은 제때 가야 하므로 급한 것으로 보낸다 (안드로이드가 절전 중에 미루지 않게)
            headers={"Urgency": "high"},
            ttl=6 * 3600,
            timeout=10,
        )
    except WebPushException as e:
        status = getattr(e.response, "status_code", None)
        if status in (404, 410):
            return "gone"
        log.warning("푸시 전송 실패 (다음에 다시): %s", status)
        return "failed"
    except Exception as e:  # 네트워크 오류 등: 알림 루프를 멈추지 않고 다음에 다시 보낸다
        log.warning("푸시 전송 실패 (다음에 다시): %s", type(e).__name__)
        return "failed"
    return "sent"


async def send(title: str, body: str, tag: str, url: str = "/", actions: list[dict] | None = None) -> bool:
    """켜 둔 기기 모두에 보낸다. 하나라도 받았으면 True"""
    if store.settings()["private_push"]:
        body = "앱에서 확인해 주세요."
    payload = json.dumps({"title": title, "body": body[:400], "tag": tag, "url": url, "actions": actions or []}, ensure_ascii=False)
    targets = devices()
    results = await asyncio.gather(*(asyncio.to_thread(_send, d, payload) for d in targets))
    for device, result in zip(targets, results, strict=True):
        if result == "gone":
            unsubscribe(device["endpoint"])
    return "sent" in results
