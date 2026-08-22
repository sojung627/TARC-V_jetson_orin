# media_server — TARC-V 영상 전담 서버 (MediaMTX)

기획서 2.1의 "WebRTC Media Server(영상 스트리밍 전담 — API 경로와 분리)" 블록.
⚠**사이트·안드로이드/iOS 다중 시청은 기획서에 없는 신규 요구**(2026-08-14 결정)
— 기획서 🔷 신규 절 반영 + 교수 확인 필요 (ugv_engine/docs/TODO.md).

MediaMTX 선정 근거: MIT 라이선스(코드공개 의무 없음 — 사용자 라이선스 요구
부합), 리눅스 단일 바이너리, 같은 스트림을 WHIP/WHEP/HLS로 동시 제공.

## 1. 흐름

```
[기체 ugv_engine] --WHIP 송출--> [MediaMTX (운용자 PC)] --+--> WHEP  : C2 LiveView·사이트 (≤1초)
 PATROL/CQB (patrol_video_enabled)                         +--> HLS   : 사이트·모바일 (3~10초)
```

- 통제관 조종 화면(C2 LiveView)은 **WHEP** — 기획서 KPI(종단간 ≤500ms) 담당.
- 참관용(사이트·앱)은 WHEP/HLS 중 선택 — 지연 정책 미정이라 둘 다 열어둠.
- 앱 형태 미정 — `viewer.html`을 WebView로 감싸는 경로를 1순위 후보로 준비.

## 2. 실행 (운용자 PC)

```bash
./run_media_server.sh     # 바이너리 없으면 수령 방법 안내 출력
```

| 용도 | URL |
|---|---|
| 로봇 송출 (WHIP) | `http://<이PC>:8889/tarc/whip` — 엔진 config `comms.webrtc_signal_url` |
| 저지연 시청 (WHEP) | `http://<이PC>:8889/tarc` (내장 페이지) 또는 `viewer.html` |
| 범용 시청 (HLS) | `http://<이PC>:8888/tarc` (내장 페이지) / `…/index.m3u8` |

## 3. 외부 공개 전 필수 — 인증 ⚠

정찰 영상이다. LAN 데모를 벗어나 인터넷에 열 때는 반드시:
1. `mediamtx.yml`에 인증 추가 — 설치한 MediaMTX 버전 문서의 `authInternalUsers`
   절 참고: 송출 계정(publish 권한, 로봇 전용)과 시청 계정(read 권한) 분리.
2. HTTPS 리버스 프록시(캐디/nginx) 뒤에 두기 — WebRTC는 원격에서 TLS 필요.
3. 엔진 쪽 URL에 자격 증명 반영 (`webrtc_signal_url`).

## 4. Phase 3 실측 항목 (기획서 10.1·10.3)

- CQB 종단간 지연 ≤500ms — WHEP 경로로 실측 (Orin Nano는 HW 인코더 부재 →
  CPU 인코딩 부하 병행 확인, Jetson판 README 특이사항)
- Wi-Fi 감쇠 구간에서 스트림 재접속 거동 (video_streamer 재시작 로직)
