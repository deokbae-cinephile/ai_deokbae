import logging

import uvicorn

from . import config

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # 물음과 자료가 주소에 남을 수 있어 접속 기록은 남기지 않는다
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run("deokbae.app:app", host="127.0.0.1", port=config.PORT, access_log=False, proxy_headers=False)
