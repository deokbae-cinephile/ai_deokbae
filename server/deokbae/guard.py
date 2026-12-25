"""접속 확인: 이 맥과 tailnet 주소로 연 우리 화면의 요청만 받는다"""

import ipaddress
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse

LOCAL_NAMES = {"localhost"}


def known_host(host: str) -> bool:
    """접속한 주소가 이 맥·tailnet의 것인지. 도메인을 이 맥으로 돌려 놓은 페이지(DNS rebinding)를 막는다"""
    try:
        name = urlsplit(f"//{host}").hostname or ""
    except ValueError:
        return False
    if name in LOCAL_NAMES or name.endswith(".ts.net"):
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def allowed(host: str, origin: str | None, fetch_site: str | None) -> bool:
    if not known_host(host):
        return False
    # Origin이 없는 요청(그림 태그 등)도 브라우저가 붙이는 Sec-Fetch-Site로 다른 사이트에서 왔는지 안다
    if fetch_site in ("cross-site", "same-site"):
        return False
    if origin is None:
        return True
    try:
        return urlsplit(origin).netloc.lower() == host.lower()
    except ValueError:
        return False


class SameSiteOnly:
    """다른 웹페이지가 이 맥의 비서를 부르거나 대화를 읽지 못하게 한다. 로그인이 없으므로 모든 요청에 적용한다"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            path = scope["path"]
            site = headers.get("sec-fetch-site")
            # 다른 앱이나 페이지의 링크를 눌러 화면을 여는 것은 받는다 (자료는 /api에만 있다)
            if headers.get("sec-fetch-mode") == "navigate" and scope["method"] == "GET" and not path.startswith("/api"):
                site = None
            if not allowed(headers.get("host", ""), headers.get("origin"), site):
                await JSONResponse({"detail": "이 주소에서 보낸 요청은 받지 않습니다"}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)
