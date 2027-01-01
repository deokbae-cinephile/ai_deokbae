# AI 덕배
<img src="web/public/icon-512.png" alt="검은 바탕에 초록색 민머리, 일자 눈썹과 턱수염이 있는 덕배의 얼굴" width="128" height="128">

**말로 물으면 말로 답하는 개인 비서**예요. 내 맥에서 돌고, 휴대폰 홈 화면의 위젯을 누르면 바로 말할 수 있어요.

> **지금 상태:** 날마다 쓰는 기능이 모두 돼요. 이슈 기반 개발 파이프라인은 준비하고 있어요([로드맵](./documents/ROADMAP.md)).

<p>
  <img src="assets/widget.png" alt="검은 홈 화면 위의 위젯. 덕배 얼굴 아래에 오늘 일정을 알려 주는 한마디가 있고, 위 양쪽에 기온과 할 일 수" width="240">
  <img src="assets/chat.png" alt="덕배 얼굴 아래로 내일 일정을 묻고 길 안내를 부탁한 대화가 보이는 화면" width="240">
  <img src="assets/today.png" alt="날씨, 일정, 할 일, 알림이 차례로 보이는 오늘 화면" width="240">
</p>

## 목차
- [한눈에 보기](#한눈에-보기)
- [기술 스택](#기술-스택)
- [설치와 실행](#설치와-실행)
- [프로젝트 구조](#프로젝트-구조)
- [개인 정보](#개인-정보)
- [관련 문서](#관련-문서)

## 한눈에 보기
한 사람이 쓰는 비서예요. 음성 인식, 답변, 목소리까지 모두 맥 안에서 처리해요.

**대화**
- **위젯**: 홈 화면에 덕배가 오늘 일정과 챙길 것을 한마디로 알려 주고, 누르면 바로 들어요
- **측면 버튼**: 길게 누르면 잠긴 화면에서도 바로 들어요
- **음성**: 단추를 누르고 말하면 소리로 답하고, 글과 자료(일정·문서·사진)를 함께 보여 줘요
- **얼굴**: 초록 점으로 그린 3D 얼굴이 듣고, 생각하고, 목소리 크기에 맞춰 입을 움직여요
- **"덕배형" 호출**: 앱을 열어 둔 동안이나 집에 켜 둔 맥에게 부르면 반응해요

**챙겨 주는 일**
- **일정과 기념일**: 음력 생일까지 7일 전, 전날, 당일에 알려요. 휴대폰에 미리 맡겨 맥이 꺼져 있어도 울려요
- **나가기 전**: 일정의 장소까지 걸리는 시간을 어림해 나갈 때를 알려요
- **출조 전날**: 물때, 바람, 파도, 안 챙긴 장비를 모아 알려요
- **할 일과 짧은 알림**: "30분 뒤에 알려 줘"처럼 말로 맡겨요
- **아침 브리핑과 저녁 정리**: 날씨, 일정, 할 일을 모아 알려요
- **가계부와 건강 기록**: 말로 적고, 합계를 물어봐요

**기억하고 찾기**
- **문서**: 내가 고른 문서에서 근거를 찾아 답해요
- **틀렸어 단추**: 잘못 들었거나 답이 틀린 대화를 모아, 고친 뒤 나아졌는지 확인해요
- **기억과 메모**: 대화에서 알게 된 것을 문서로 남기고, 바로 취소할 수 있어요
- **사진과 공유**: 사진을 보고 답하고, 다른 앱에서 공유한 글·링크·사진을 저장해요
- **인터넷 검색**: 모르는 것을 물으면 바로 찾아 답해요
- **맛집과 길 안내**: 못 먹는 음식은 빼고 좋아하는 음식부터 찾고, 네이버 지도·티맵·카카오맵을 목적지를 넣은 채 열어요

## 기술 스택
- **화면:** React, Vite, TypeScript, Tailwind CSS, Zod, WebGL2(3D 얼굴)
- **안드로이드:** Kotlin(앱과 홈 화면 위젯, 덧붙인 라이브러리 없음)
- **서버:** Python, FastAPI, SQLite
- **음성:** macOS 내장 받아쓰기(Swift 도우미), Qwen3-TTS로 만든 덕배 목소리(mlx-audio)
- **LLM:** LM Studio(OpenAI 호환 API, 로컬 모델)
- **테스트:** pytest, Vitest, Testing Library, axe, JUnit
- **접속:** Tailscale Serve(내 기기만)

화면 디자인은 [PixelCorp](https://github.com/deokbae-cinephile/PixelCorp)의 초록 단말기 화면을 이어받아요. 글꼴은 [갈무리](https://github.com/quiple/galmuri)(SIL OFL 1.1)예요.

## 설치와 실행
macOS 26 이상, Python 3.14 이상, Node.js, LM Studio, Tailscale이 필요해요. 안드로이드 앱을 만들려면 JDK 21과 Android SDK도 있어야 해요.

```bash
./scripts/deokbae setup    # 설치와 빌드
./scripts/deokbae start    # 맥을 켤 때마다 저절로 켜지게 하고, 내 기기에서만 보이는 주소를 열기
./scripts/deokbae apk      # 안드로이드 설치 파일 만들기 (휴대폰에서 열 주소를 알려 줘요)
./scripts/deokbae status   # 상태와 주소
./scripts/deokbae stop     # 끄기
```

덕배 목소리를 설치하는 방법은 [아키텍처](./documents/ARCHITECTURE.md#덕배-목소리)에 있어요. 없으면 맥 내장 목소리로 읽어요.

## 프로젝트 구조
```
android/    안드로이드 앱과 홈 화면 위젯
web/        대화 화면과 3D 얼굴
server/     대화·일정·알림·문서 찾기
voice/      받아쓰기와 목소리 도우미
scripts/    설치하고 켜고 끄는 도구
documents/  공개 문서(로드맵·구조·디자인·문서 형식)
```

## 개인 정보
이 저장소는 공개지만, 쓰는 사람의 정보는 올리지 않아요.

- 개인 문서(`vault/`), 대화 기록, 알림 키는 맥에만 두고 커밋하지 않아요. CI가 개인 폴더가 올라왔는지 확인해요
- 녹음은 글로 바꾼 뒤 바로 지워요
- 밖으로 나가는 것은 날씨를 볼 곳의 대략적인 좌표, 검색어와 찾는 장소 이름, 출조 일정 조회, 푸시 알림뿐이에요([자세히](./SECURITY.md))

## 관련 문서
1. [쓰는 법 (USER-GUIDE.md)](./documents/USER-GUIDE.md): 할 수 있는 일과 말하는 방법, 알림, 화면
2. [설치 (SETUP.md)](./documents/SETUP.md): 준비물, 맥과 휴대폰 설치, 설정 값
3. [문제 해결과 백업 (RUNBOOK.md)](./documents/RUNBOOK.md)
4. [로드맵 (ROADMAP.md)](./documents/ROADMAP.md): 단계별 작업과 진행 현황
5. [아키텍처 (ARCHITECTURE.md)](./documents/ARCHITECTURE.md): 구성과 자료의 흐름
6. [디자인 (DESIGN.md)](./documents/DESIGN.md): 색, 글꼴, 얼굴, 위젯
7. [문서 형식 (DATA-FORMAT.md)](./documents/DATA-FORMAT.md): 일정·할 일·기억을 적는 방법
8. [개발 (DEVELOPMENT.md)](./documents/DEVELOPMENT.md): 검사, 가상 휴대폰, 릴리스
9. [서버 API (API.md)](./documents/API.md)
10. [보안과 개인 정보 (SECURITY.md)](./SECURITY.md)
11. [개발 규칙 (AGENTS.md)](./AGENTS.md) · [변경 기록 (CHANGELOG.md)](./CHANGELOG.md) · [라이선스 (MIT)](./LICENSE)
