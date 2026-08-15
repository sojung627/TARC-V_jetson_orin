# TODO — 작업 분해 · 확인 필요 항목

> 기획서 11장(미확정 ①~⑦)과 2026-08-14 구축 시 발견 항목의 추적표.
> 상태: ☐ 미착수 · ◐ 부분 반영 · ☑ 해소

## 기획서 11장 미확정 항목

- ◐ **① RETURN 상태 DB 반영** — 엔진 상태기에는 RETURN 구현 완료.
  c2_server schema.sql의 status CHECK에도 RETURN 포함해 둠 — **PDF 원본
  담당자(교수) 확인 필요**: DB 열거값 공식 추가 여부.
- ◐ **② Maps 테이블 부재** — 엔진은 maps/ 파일( map_id.yaml + .pgm )로 관리,
  Waypoints.map_id는 파일명과 일치시키는 관행으로 우회. 정식 Maps 테이블
  설계는 미정.
- ☑ **③ 탑재 컴퓨터 기종** — 2026-08-14 사용자 결정: RPi4 4GB / Jetson Orin
  Nano 두 벌을 병행 구축해 비교 (이 폴더 구조 자체가 그 결정).
- ◐ **④ WEAPON 탐지 데이터셋** — TARC-V_model_training 폴더에 로드맵·학습
  코드 구축 (RTX 5080 학습). 학습 완료 후 class_map에 WEAPON 추가.
- ◐ **⑤ 추론 위치** — 기본 관제측(PDF 확정) + 온보드 토글(config_onboard.yaml)
  양쪽 구현. 두절 중 탐지 공백은 온보드 프리셋으로 보완 가능.
- ☐ **⑥ 누락 PDF 4매** — 원본 확보 시 기획서 2~5장과 대조·정정.
- ☐ **⑦ 다기체 운용 범위** — 코드·DB는 robot_id 전제 유지, MVP는 1대.

## 2026-08-14 구축 검토에서 추가된 항목

- ☐ **배터리 측정 회로** — battery_pct 출처 미정의 (RPi4·Jetson 모두 ADC 없음).
  후보: TurtleBot3 OpenCR(/battery_state 무료 제공) · INA219 모듈.
  확정 시 `src/safety/battery_reader.py` RosBatteryReader 구현 + config 전환.
- ☐ **구동계(모터 드라이버)** — cmd_vel → 실제 모터 경로 미정의. TurtleBot3면
  OpenCR가 cmd_vel 구독 — 별도 코드 불요. 자작 섀시면 드라이버 노드 신규 필요.
- ☐ **LiDAR 기종·드라이버** — /scan 발행 노드가 기종 종속 (LDS-01, RPLIDAR 등).
- ☐ **RETURN 복귀 지점 좌표** — 현재 config 초안(0,0). 기지/도킹 위치 확정 시 갱신.
- ☐ **라이선스 정리** — ultralytics(YOLOv8n)는 AGPL-3.0: 코드공개 의무.
  사용자 요구(2026-08-14 — 상업 가능·코드공개 의무 없음)와 충돌 →
  TARC-V_model_training의 Apache-2.0 스택으로 자체 학습 후 교체가 정식 경로.
  **PDF 확정(YOLOv8n)과 어긋나므로 교수 확인 필요.**

- ☐ **다중 플랫폼 스트리밍 (신규 요구 — 기획서 미반영 ⚠)** — 2026-08-14 사용자
  결정: 사이트+안드로이드/iOS 참관 스트리밍 지원 예정. 미디어 서버(MediaMTX·
  MIT)+웹 뷰어(`media_server/`)까지 구축, 엔진 송출은 WHIP 표준으로 전환.
  시청 지연 정책(WHEP/HLS 병행 개방)·앱 형태(WebView 1순위 후보)는 미정.
  **기획서 🔷 신규 절 반영 + 교수 확인 필요.** 외부 공개 전 인증 활성 필수
  (media_server/README.md 3절).

## 실기(Phase별) 검증 항목

- ☐ Phase 1 — **PyInstaller rclpy 번들 검증** (기획서 5.3 최우선): `./run` 기동
  후 SLAM·Nav2 연결까지. 실패 시 run_linux.sh + systemd 폴백.
- ☐ Phase 2 — SLAM 서비스명(/slam_toolbox/save_map)·Nav2 액션(navigate_to_pose)
  실측 확인 (slam_interface·nav_controller ⚠표시부). 순찰 1주회 무개입 완주.
- ☐ Phase 3 — WebRTC 종단간 지연 ≤500ms 실측 (video_streamer + 미디어 서버 시그널링
  규약 합의). 모드 전환 무중단.
- ☐ Phase 4 — KPI 4종 실측 (기획서 10.3).
