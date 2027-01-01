# 개발

## 검사

```bash
cd server && venv/bin/pip install -r requirements-dev.txt
venv/bin/ruff check . && venv/bin/ruff format --check . && venv/bin/python -m pytest -q
cd web && npm run lint && npm run format:check && npm test && npm run build
cd android && ./gradlew assembleDebug testDebugUnitTest lintDebug    # JDK 21
```

CI(`.github/workflows/ci.yml`)도 같은 검사를 합니다. 문서만 바뀌면 검사를 건너뛴 채 성공하고, **개인 폴더 확인**은 늘 돕니다.

## 실제 기록과 섞이지 않게 켜기

```bash
cd server
export DEOKBAE_DATA=/tmp/d DEOKBAE_VAULT=/tmp/v DEOKBAE_BACKUP=/tmp/b DEOKBAE_PORT=8791
venv/bin/python -m deokbae
```

백업 위치까지 바꾸지 않으면 시험 자료가 실제 백업 폴더에 들어갑니다. 화면만 고칠 때는 `cd web && npm run dev`를 쓰며 `/api`는 8790번 서버로 갑니다.

## 가상 휴대폰

```bash
emulator -avd <이름> -read-only -port 5580
adb -s emulator-5580 reverse tcp:8790 tcp:8791
cd android && ./gradlew installDebug
```

주소를 넘기지 않고 만든 앱은 `http://localhost:8790`을 봅니다. 디버그 빌드만 localhost에 암호화 없이 접속할 수 있습니다.

| 확인할 것 | 명령 |
|---|---|
| 위젯을 누른 것처럼 열기 | `adb shell am start -a io.github.deokbae.LISTEN -n io.github.deokbae/.MainActivity` |
| 브리핑 알림을 누른 것처럼 열기 | `adb shell am start -a io.github.deokbae.READ --es kind briefing -n io.github.deokbae/.MainActivity` |
| 측면 버튼으로 부르기 | `adb shell cmd role add-role-holder android.app.role.ASSISTANT io.github.deokbae` 뒤 `adb shell input keyevent --longpress KEYCODE_ASSIST` |
| 예약한 알림 보기 | `adb shell dumpsys alarm \| grep deokbae` |

안드로이드 15부터는 앱이 상태 표시줄과 아래 버튼 줄 밑까지 펼쳐집니다. 화면 틀을 고치면 안드로이드 15 이상에서, 없으면 `setContentView` 앞에 `window.setDecorFitsSystemWindows(false)`를 잠시 넣고 확인합니다. 버튼 방식(`adb shell cmd overlay enable com.android.internal.systemui.navbar.threebutton`, 제스처 방식 `…navbar.gestural`은 `disable`)에서 탭이 가리지 않는지, 키보드를 열었을 때 입력칸이 보이는지 봅니다.

음성 대화는 크롬의 `--use-file-for-fake-audio-capture`에 WAV를 넣어 처음부터 끝까지 시험할 수 있습니다.

## 지키는 것
- 모델이 어겨도 되는 규칙은 코드로 막습니다: 호칭(`manner.py`), 날짜 계산(`dates.py`), 검색어의 개인 정보(`web.clean`), 못 먹는 음식(`memory.avoids`)
- 새 기능은 `server/deokbae/skills/`에 `@skill`로 등록합니다. 답은 `say`(그대로 말함), `data`(모델이 글로 씀), `cards`(화면 자료)로 나눕니다
- 카드의 모양이 늘면 `web/src/api.ts`의 `Card`와 `Item`에도 더합니다

## 버전과 릴리스
Semantic Versioning을 따릅니다. 버전은 `server/deokbae/__init__.py`, `web/package.json`, `android/app/build.gradle.kts`(`versionCode`도 1 올림) 세 곳에 있습니다. `CHANGELOG.md`를 적고 병합한 뒤 `./scripts/deokbae setup && ./scripts/deokbae start && ./scripts/deokbae apk`로 맥과 휴대폰에 올립니다.
