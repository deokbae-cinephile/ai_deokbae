# 설치

맥 한 대와 안드로이드 휴대폰 한 대를 기준으로 합니다.

## 1. 준비물

| 것 | 쓰는 곳 |
|---|---|
| macOS 26 이상(Apple 칩, 메모리 64GB에서 확인) | 서버, 받아쓰기, 목소리, 모델 |
| Python 3.14 이상, Node.js 24 이상, Xcode 명령줄 도구 | 서버와 화면 |
| [LM Studio](https://lmstudio.ai) | 로컬 모델. 서버를 켜고 대화 모델을 하나 받아 둡니다 |
| [Tailscale](https://tailscale.com) | 휴대폰에서 맥에 접속. 맥과 휴대폰에 같은 계정으로 로그인합니다 |
| JDK 21, Android SDK 36 | 안드로이드 앱을 만들 때만 |

## 2. 맥

```bash
git clone https://github.com/deokbae-cinephile/ai_deokbae.git && cd ai_deokbae
./scripts/deokbae setup
./scripts/deokbae start
```

`start`는 맥을 켤 때마다 서버가 저절로 켜지게 하고, 내 기기에서만 보이는 `https://<맥 이름>.<tailnet>.ts.net:8443` 주소를 엽니다.

### 덕배 목소리
[ARCHITECTURE.md의 덕배 목소리](ARCHITECTURE.md#덕배-목소리)대로 설치합니다. 하지 않으면 맥 내장 목소리로 읽습니다.

### 설정 값
저장소 맨 위 `.env`에 적습니다. 모두 비워도 됩니다.

| 이름 | 쓰는 곳 | 없으면 |
|---|---|---|
| `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | 네이버 클라우드 API HUB의 검색(지역, 웹문서) | 장소를 이름으로 찾지 못하고 지도만 엽니다 |
| `NGMG_URL`, `NGMG_KEY`, `NGMG_EMAIL`, `NGMG_PASSWORD` | 출조 일정(읽기 전용 계정) | 출조 일정을 빼고 답합니다 |
| `DEOKBAE_LLM_MODEL`, `DEOKBAE_LLM_URL` | 기본 모델과 LM Studio 주소 | `qwen4-35b-a3b-mlx`, `http://127.0.0.1:1234/v1` |
| `DEOKBAE_PORT` | 서버 포트 | 8790 |
| `DEOKBAE_VAULT`, `DEOKBAE_DATA`, `DEOKBAE_BACKUP` | 개인 문서, 기록, 백업의 위치 | `vault/`, `data/`, 저장소 옆 `ai_deokbae-backup/` |

바꾼 뒤에는 `./scripts/deokbae start`를 다시 합니다.

## 3. 휴대폰

1. 맥에서 `./scripts/deokbae apk`를 실행하면 내려받을 주소가 나옵니다
2. 휴대폰에서 Tailscale을 켜고 그 주소를 브라우저로 열어 설치합니다. "출처를 알 수 없는 앱" 안내가 나오면 브라우저에 허용합니다
3. 앱을 열면 나오는 창에서 위젯을 추가합니다
4. 마이크, 위치, 알림 권한은 처음 필요할 때 묻습니다

새 버전도 같은 주소에서 받아 그 위에 설치합니다. 접속 주소는 앱을 만들 때 들어가므로 맥 이름이나 tailnet이 바뀌면 앱을 다시 만듭니다.

### 측면 버튼으로 부르기
1. 설정 → 유용한 기능 → 측면 버튼 → **길게 누르기**를 **디지털 어시스턴트**로 둡니다
2. 그 옆 톱니바퀴(또는 설정 → 애플리케이션 → 기본 앱 → 디지털 어시스턴트 앱)에서 **AI Deokbae**를 고릅니다

메뉴 이름은 One UI 버전에 따라 조금 다를 수 있습니다. 제미나이 대신 덕배가 열리며, 같은 곳에서 되돌립니다. 잠긴 휴대폰을 다른 사람이 들고 물을 수 있으니, 걱정되면 앱의 설정에서 **잠금 화면에서도 듣기**를 끕니다.

### 갤럭시에서 알림이 늦으면
설정 → 배터리 → 백그라운드 앱 사용 제한에서 AI Deokbae를 **절전 예외 앱**에 넣습니다. Tailscale도 함께 넣으면 위젯과 브리핑이 제때 갱신됩니다.
