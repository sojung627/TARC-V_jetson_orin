# c2_server — TARC-V 관제 백엔드 (Node.js)

기획서 2.1·8장 구현: REST API + WebSocket 브릿지 + DB 영속화.
운용자 PC(리눅스)에서 돌며 **기체 하드웨어와 무관** — RPi4/Jetson 두 폴더의
내용이 동일하다 (수정 시 양쪽 반영 필요 — 2026-08-14 사용자 선택 구성).

## 실행

```bash
npm install
npm run init-db     # 스키마 생성 + 로봇 1대 등록
npm start           # 기본 포트 8000
```

## 구성

| 파일 | 역할 |
|---|---|
| `server.js` | REST(기획서 8.1) + WS 브릿지(/telemetry, /cmd_vel) + 스냅샷 정적 제공 |
| `src/db.js` | SQLite 접근 — 상태/이력 분리 원칙 (기획서 7.1) |
| `src/notifier.js` | 텔레그램 경보 푸시 — 스냅샷 사진+시청 링크 (2026-08-18 앱 연동) |
| `schema.sql` | 테이블 4종 + 인덱스 (기획서 7장 그대로 · RETURN 확장분 표기) |

## 텔레그램 경보 알림 설정 (앱 연동 — 2026-08-18)

경보(침입 탐지)가 뜨면 폰 텔레그램으로 스냅샷 사진 + 실시간 시청 링크가 온다.
환경 변수 3개만 설정하면 되고, 미설정이면 알림만 꺼진 채 정상 동작한다.

1. 텔레그램 앱에서 `@BotFather` 검색 → `/newbot` → 봇 이름 지정 → **토큰** 발급
2. 만든 봇을 검색해 **아무 메시지나 1회 전송** (대화 개시)
3. 브라우저에서 `https://api.telegram.org/bot<토큰>/getUpdates` 열어
   `"chat":{"id":숫자}` 의 숫자 = **chat id**
4. 실행 전 환경 변수 설정:

```bash
export TELEGRAM_BOT_TOKEN="123456:ABC-..."
export TELEGRAM_CHAT_ID="123456789"
export TARCV_C2_HOST="<관제PC 실제 LAN IP>"          # ugv_engine·vision_server와 공용
export VIEWER_URL="http://${TARCV_C2_HOST}:8889/tarc" # media_server 시청 페이지
npm start
```

- 팀원 여러 명이 받으려면 그룹을 만들어 봇 초대 후 그룹 chat id(음수)를 쓴다.
- 알림 중복 억제는 vision 계층의 쿨다운(10초)이 담당 — 여기서 추가 억제 없음.

## 메모

- DB는 MVP용 SQLite(`tarc_v.db`) — PDF는 DBMS 미지정. 교체 시 db.js만 손대면 된다.
- `POST /internal/alerts`는 vision_server 전용 내부 경로(🔷 신설 — PDF 미정의분).
- `POST /api/missions/start`는 해당 robot_id의 UGV command WebSocket 연결과
  mission ACK를 확인한 뒤에만 성공한다. 미연결·지도/Nav2 실패는 오류로 반환한다.
- **웨이포인트 저장 API (2026-08-18 신설)**: `POST /api/waypoints`
  (`{ map_id, waypoints: [{coord_x, coord_y, sequence_order?}] }` — 같은 map_id
  기존 경로 교체) · 조회 `GET /api/waypoints?map_id=…`. 종전에는 DB 직접
  INSERT뿐이라 저장 수단이 사실상 없었다 (팀 검토로 발견). 프론트 지도 클릭
  입력은 추후.
- **빈 경로 순찰 가드 (2026-08-18)**: PATROL 시작 시 해당 map_id에 저장된
  웨이포인트가 없으면 임무 기록 전에 400으로 거부. 엔진에도 2차 방어 있음.
