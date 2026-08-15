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
| `schema.sql` | 테이블 4종 + 인덱스 (기획서 7장 그대로 · RETURN 확장분 표기) |

## 메모

- DB는 MVP용 SQLite(`tarc_v.db`) — PDF는 DBMS 미지정. 교체 시 db.js만 손대면 된다.
- `POST /internal/alerts`는 vision_server 전용 내부 경로(🔷 신설 — PDF 미정의분).
- 웨이포인트 입력 API는 PDF에 없다 — MVP는 `sqlite3 tarc_v.db` 직접 INSERT 또는
  `store.insertWaypoint` 활용 스크립트로 넣는다 (추후 프론트 지도 클릭 입력 예정).
