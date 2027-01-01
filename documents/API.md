# 서버 API

`127.0.0.1:8790`에서만 열리고 Tailscale Serve로 내 기기에서만 보입니다. 로그인은 없으며, 접속 주소와 출처가 우리 화면이 아니면 403입니다. 오류는 `{"detail": "까닭"}`으로 옵니다.

## 대화

| 주소 | 하는 일 |
|---|---|
| `POST /api/listen` | WAV(16비트)를 글로 바꿈 → `{text}`. `?wake=true`면 부른 말일 때만 `{called, text}` |
| `POST /api/chat` | `{text, spoken, image, lat, lon, card}` → 한 줄에 하나씩 오는 조각(아래) |
| `POST /api/confirm` | 확인 카드의 `{id, action, args}`. 같은 `id`는 한 번만 저장 |
| `POST /api/read` | `{text}`를 덕배 목소리로 읽음 → `audio` 조각 |
| `GET /api/messages` | 지난 대화. `?before=`, `?q=` |
| `DELETE /api/messages/{id}` | 대화 지우기 |
| `POST /api/feedback` | 틀린 답 모으기 |

`/api/chat`의 조각(NDJSON): `user`(들은 말), `delta`(답 글), `card`(자료), `audio`(WAV base64), `notice`(안내), `done`, `memory`(새로 기억한 것)

## 오늘과 기록

| 주소 | 하는 일 |
|---|---|
| `GET /api/today` | 일정, 할 일, 알림, 출조, 날씨. 위젯도 이것을 봄 |
| `GET /api/alarms` | 앞으로 두 주 동안 울릴 알림. 휴대폰이 받아 가면 맥은 같은 것을 보내지 않음 |
| `GET /api/briefing/{briefing,evening,fishing}` | 아침 브리핑, 저녁 정리, 내일 출조 |
| `GET /api/records` | 기억, 가계부(`?month=`), 건강 기록 |
| `POST /api/schedule` | `{action: event 또는 anniversary, args}` |
| `POST /api/todos`, `POST /api/todos/mark` | 할 일 넣기, 끝내기·미루기 |
| `POST /api/remove/{schedule,todos,money,health,memory}` | `{line}`: 문서의 그 줄 지우기 |
| `POST /api/reminders/{id}/{snooze,done,remove}` | 짧은 알림 |
| `POST /api/share` | 공유한 글·링크·사진. 같은 `id`는 한 번만 저장 |
| `POST /api/here` | 지금 위치(약 1km로 줄여 마지막 것만 둠) |

## 문서와 설정

| 주소 | 하는 일 |
|---|---|
| `GET /api/doc`, `GET /api/image` | 보관함의 문서와 사진(`?path=`) |
| `GET /api/settings`, `PUT /api/settings` | 말투, 목소리, 브리핑 시각, 지역, 길 안내 앱, 모델 등 |
| `GET /api/models` | LM Studio에서 고를 수 있는 모델 |
| `POST /api/words` | 낱말 목록에 더하기 |
| `GET /api/status` | 버전, 모델, 백업 상태 |
| `/api/push*` | 브라우저 푸시(맥에서 쓸 때) |
