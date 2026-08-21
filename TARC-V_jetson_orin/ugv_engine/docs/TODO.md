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
- ☑ **③ 탑재 컴퓨터 기종** — 2026-08-14 병행 비교 결정 → **2026-08-18 확정:
  TurtleBot3(OpenCR 실물 보유 확인) + Jetson Orin Nano 단독** (기획서 0.2).
  RPi4 판은 보관용으로 전환.
- ◐ **④ WEAPON 탐지 데이터셋** — TARC-V_model_training 폴더에 로드맵·학습
  코드 구축 (RTX 5080 학습). 학습 완료 후 class_map에 WEAPON 추가.
- ◐ **⑤ 추론 위치** — 기본 관제측(PDF 확정) + 온보드 토글(config_onboard.yaml)
  양쪽 구현. 두절 중 탐지 공백은 온보드 프리셋으로 보완 가능.
- ☐ **⑥ 누락 PDF 4매** — 원본 확보 시 기획서 2~5장과 대조·정정.
- ☐ **⑦ 다기체 운용 범위** — 코드·DB는 robot_id 전제 유지, MVP는 1대.

## 2026-08-14 구축 검토에서 추가된 항목

- ◐ **배터리 측정 회로** — TurtleBot3 확정(2026-08-18)으로 OpenCR /battery_state
  채택. `RosBatteryReader` 구현 + config `battery_source: ros` 전환 완료.
  남은 것: 실기에서 percentage/voltage 어느 쪽이 채워지는지 확인 +
  전압→% 경계(battery_v_full 12.6 / battery_v_empty 10.8) 실측 보정.
- ☑ **구동계(모터 드라이버)** — TurtleBot3 확정: OpenCR가 cmd_vel 구독해 모터
  구동 (turtlebot3-bringup) — 별도 코드 불요 (2026-08-18 사용자 확인).
- ◐ **LiDAR 기종·드라이버** — 2026-08-18 재확정: **LDS LiDAR 항법** (야간 경비 —
  능동 센서 필수, 기획서 0.3. 당일 오전의 "LiDAR 제외·캠 항법"은 C920e가 깊이 없는
  일반 웹캠이라 철회). 기종은 **LDS-02로 확정** (실물 확인 — `export
  LDS_MODEL=LDS-02`, 드라이버 ld08). 남은 것: Jetson USB 연결·/scan 발행 실기
  확인. 탐지 카메라는 Logitech C920e 확정.
- ◐ **Jetson 전원 방식** — **확정 (2026-08-18)**: USB PD 45W 이상 보조배터리 +
  **15V** 고정 출력(PD 트리거) 케이블 → DC 배럴(5.5×2.5mm, 허용 9~20V —
  공식 캐리어 보드 사양서. 12V는 삼성 배터리 프로파일 생략 관행으로 제외).
  20000mAh(약 74Wh)급 — 15W 모드 기준 4시간 이상으로 구동 배터리(약 2시간)보다
  길어 용량 설계 조건 충족 (기획서 0.4). TB3 LiPo 직결은 비권장으로 확정.
  남은 것: 보조배터리·트리거 케이블 실물 확보, 실기 런타임 실측, 전력 모드
  검증(15W 시작 — MAXN은 CQB 영상 인코딩 부하 실측 후). 정밀 감시 필요 시 INA219.
  **65W 배터리 업그레이드 불필요 판단 (2026-08-18)**: PD 규격상 15V 고정 출력은
  어느 배터리든 3A(45W)가 천장 (5A는 20V+E-Mark 전용, 20V는 Orin 허용 상한이라
  배제). MAXN 최악 예상도 약 33W(모듈 25 + 캐리어 5 + USB 3)로 45W 내.
  구매 확정 (2026-08-18): 배터리 = 삼성 EB-P4520XUEGKR (EB-P4520의 정식
  품번 — 베이지·국내향, 20000mAh/45W/PD3.0/72Wh). ⚠케이블은 **15V 고정형**으로
  — 삼성 45W 계열은 12V 프로파일 생략 관행이라 12V 전용 트리거는 동작 위험.
  케이블 **구매 완료** (2026-08-18 최종): C Type PD to DC 변환 젠더,
  버튼형 전압 선택(5/9/12/15/20V)·전압 표시창·DC 팁 10종 세트.
  운용 수칙: ①팁은 **5.5x2.5** 사용 (2.1과 혼동 주의 — Orin 핀 2.5mm)
  ②**15V로 설정** ③전원 인가할 때마다 표시창 15V 확인 (버튼형은 분리 시
  기본값 리셋되는 제품 多 — 5V 리셋이면 부팅만 안 됨, 고장 아님)
  ④탑재 시 버튼 눌림 방지 테이프 + 진동 고정.
  탈락 이력: ada-5451(해외 2주) · 디바이스마트 모듈 조합(준비 기간 1주+) ·
  Coms 65W 젠더(20V 고정 — 상한 마진 0).
  도착 후 검증: 무부하 15V·중심 극성(+) 확인 → Jetson 연결 → IDLE 30분
  방치로 배터리 저부하 자동 꺼짐 확인.
- ☑ **TB3 모델명** — **Burger 확정 (2026-08-18 사용자 확인)**.
  bringup_ros.sh `TURTLEBOT3_MODEL=burger`·config `target_hw` 반영 완료.
- ☐ **야간 탐지 보강 (신규)** — C920e는 IR 컷 필터라 적외선 조명 불가 —
  가시광 조명(위하 효과 겸용) 또는 IR 카메라 추가 검토 (기획서 10.2·0.3).
- ☐ **RETURN 복귀 지점 좌표** — 현재 config 초안(0,0). 기지/도킹 위치 확정 시 갱신.
- ☐ **라이선스 정리** — ultralytics(YOLOv8n)는 AGPL-3.0: 코드공개 의무.
  사용자 요구(2026-08-14 — 상업 가능·코드공개 의무 없음)와 충돌 →
  TARC-V_model_training의 Apache-2.0 스택으로 자체 학습 후 교체가 정식 경로.
  **PDF 확정(YOLOv8n)과 어긋나므로 교수 확인 필요.**

- ◐ **다중 플랫폼 스트리밍·앱 연동 (신규 요구 — 기획서 미반영 ⚠)** — 2026-08-14
  참관 스트리밍 결정 → **2026-08-18 앱 형태 확정: 텔레그램 봇 알림(경보 시
  스냅샷+시청 링크 푸시 — c2_server/src/notifier.js, env 3개 설정) + 모바일
  브라우저 시청(media_server viewer.html)**. PATROL 중 WebRTC 상시 송출로
  채널 정책 변경(comms.patrol_video_enabled — 엔진 반영 완료).
  남은 것: Jetson CPU 인코딩+추론 동시 부하 실측(15W 모드 — 과부하면 해상도
  하향), 시청 지연 정책(WHEP/HLS), 외부 공개 전 media_server 인증 활성
  (media_server/README.md 3절), **기획서 신규 절 반영 + 교수 확인.**

## 팀원 제안 4건 처리 (2026-08-18 — 원본 파일은 미수령, 본선에서 직접 처리)

- ☑ **1. C2 경로저장** — 오류의 실체는 "저장 API 부재". `POST /api/waypoints`
  (map_id 단위 교체 저장)·`GET /api/waypoints` 신설로 해소.
- ☑ **2. 빈 웨이포인트 PATROL 방지** — c2_server(임무 기록 전 400 거부) +
  엔진 `_on_mission_start`(2차 방어) 이중 가드.
- ☑ **3. ROS 배터리 읽기** — 본선에 이미 구현(RosBatteryReader — OpenCR).
  팀원 사본과 바이트 동일 확인 — 별도 구현이 있다면 폐기하고 본선 사용.
- ☐ **4. HX711 로드셀 텔레메트리** — **보류**: 경비 목적·기획서·텔레메트리
  규약(8.3)·DB 스키마 어디에도 근거 없음. 팀원에게 용도 확인 후 정당하면
  기획서 신규 절 + 스키마 확장으로 정식 반영 (주말 git 병합 때 결정).

## 실기(Phase별) 검증 항목

- ☐ Phase 1 — **PyInstaller rclpy 번들 검증** (기획서 5.3 최우선): `./run` 기동
  후 SLAM·Nav2 연결까지. 실패 시 run_linux.sh + systemd 폴백.
  **systemd 2단 체인 검증 포함**: 전원 인가 → tarcv_bringup → ugv_engine →
  IDLE 도달(관제 /api/robots 확인)까지 무개입. bringup_ros.sh의 대기 시간
  (5초/3초)·launch 인자도 이때 실측 보정.
- ☐ Phase 2 — SLAM 서비스명(/slam_toolbox/save_map)·Nav2 액션(navigate_to_pose)
  실측 확인 (slam_interface·nav_controller ⚠표시부). LDS-02 /scan 발행 확인
  (`export LDS_MODEL=LDS-02` — Jetson USB). 순찰 1주회 무개입 완주 —
  **야간(저조도) 조건 포함**.
- ☐ Phase 3 — WebRTC 종단간 지연 ≤500ms 실측 (video_streamer + 미디어 서버 시그널링
  규약 합의). 모드 전환 무중단.
- ☐ Phase 4 — KPI 4종 실측 (기획서 10.3).
