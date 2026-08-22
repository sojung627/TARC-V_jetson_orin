# TARC-V — Jetson Orin Nano Developer Kit 판

> 자율 정찰 UGV (기획서: TARC-V_기획서_초안.md 기준 구현, 2026-08-14 구축)
>
> **2026-08-18 확정 (기획서 0장)** — 목적: **자율 경비**(PATROL 주 임무, CQB는 보조) ·
> 플랫폼: **TurtleBot3 Burger(OpenCR 구동계) + Jetson Orin Nano** · 센서 분업:
> **LDS-02 LiDAR 항법 + Logitech C920e 탐지** (야간 경비 요건 — 0.3절 재확정).
> 자매판 `TARC-V_rpi4`는 병행 비교 종료 — **보관용**. 이 판이 단독 기준이다.

## 구성 (기획서 2.1 4계층 중 SW 전부)

| 폴더 | 계층 | 실행 위치 |
|---|---|---|
| `ugv_engine/` | 탑재 SW — 임무 상태기·항법·페일세이프·통신 | **기체(Jetson)** |
| `c2_server/` | 관제 백엔드 — REST·WS 브릿지·DB (Node.js) | 운용자 PC |
| `vision_server/` | 관제 추론 — YOLO·경보 승격 (FastAPI) | 운용자 PC |
| `frontend/` | C2 대시보드 — 지도·영상·상태·조이스틱 (React) | 운용자 PC |
| `media_server/` | 영상 전담 — WHIP 수신·WHEP/HLS 제공 (MediaMTX) + 시청 페이지 | 운용자 PC |

관제측 3종은 기체 하드웨어와 무관해 두 판의 내용이 같다 — 수정 시 양쪽 반영.

## Jetson 판 특이사항 (2026-08-14 검토)

- **OS 전제 ⚠**: ROS 2 Humble은 Ubuntu 22.04 필요 → **JetPack 6.x**(Ubuntu 22.04
  기반)로 플래시할 것. JetPack 5(Ubuntu 20.04)에서는 Humble 공식 설치 불가.
- **카메라 2계통**: USB(V4L2) 기본 + **CSI 카메라는 GStreamer** —
  `config.yaml camera.gst_pipeline`에 nvarguscamerasrc 파이프라인 주석 예시 있음.
- **온보드 추론이 이 판의 주력** (`configs/config_onboard.yaml` — device: cuda,
  imgsz 640): Wi-Fi 두절 중 탐지 공백(기획서 11장 ⑤)을 실질적으로 메우는 쪽은
  Jetson이다. 최적화는 TensorRT 변환(학습 폴더 export 참고)이 다음 단계.
- **영상 인코딩 주의 ⚠**: Orin Nano는 **하드웨어 영상 인코더(NVENC)가 없다** —
  WebRTC 인코딩이 CPU 부담이라 CQB 지연 500ms 목표(기획서 10.3)에 영향 가능.
  Phase 3 실측에서 해상도·비트레이트 절충 필요.
- **센서 분업 (2026-08-18 재확정)**: 항법 = **TB3 LDS-02 LiDAR**(실물 확인 확정) —
  USB 변환 보드로 **Jetson USB에 연결**, turtlebot3-bringup의 드라이버(ld08)가
  /scan 발행 (`export LDS_MODEL=LDS-02`). 탐지·영상 = **Logitech C920e**. 야간 경비 요건상 항법은 능동 센서가
  필수고 C920e는 깊이가 없어 항법용 불가 (기획서 0.3). 야간 '탐지' 보강은 조명 —
  C920e는 IR 컷이라 적외선 조명 불가, 가시광 조명 또는 IR 카메라 추가 검토.
- **전원 2계통 (기획서 0.4)**: TB3 LiPo → OpenCR(모터) + **Jetson 별도 전원 —
  방식 확정(2026-08-18): USB PD 45W+ 보조배터리(삼성 EB-P4520XUEGKR) + **15V**
  PD 트리거 케이블 → DC 배럴**(허용 9~20V — LDS·C920e는 Jetson USB 5V에서
  급전. 삼성 배터리는 12V 프로파일 생략 관행이라 12V 케이블 금지). OpenCR 게이지는
  구동 배터리만 측정 — Jetson 전원은 감시 밖이라 20000mAh급으로 구동 배터리보다
  오래 버티게 설계 (전력 모드는 15W 시작 — MAXN은 실측 후).

## 설치·실행 순서

```
[기체 Jetson]
  1. JetPack 6.x 플래시 → ROS 2 Humble + slam-toolbox + navigation2
     + turtlebot3-bringup 설치 (LDS 드라이버 포함 — LDS는 Jetson USB 연결)
  2. export TARCV_C2_HOST=<관제PC 실제 LAN IP>   # 통신·영상 주소의 단일 설정
  3. cd ugv_engine && ./scripts/setup_linux.sh
  4. ./scripts/run_linux.sh --debug                          # 오늘 PERSON 시연: 관제 추론 기본판
  5. ./scripts/run_linux.sh --config configs/config_onboard.yaml   # model.onnx 검증 후 사용
  6. ./scripts/make_executable.sh                            # 단일 실행파일 ./run
  7. systemd 2단 등록 — 전원만 켜면 ROS 스택 → 엔진 순서로 자동 기동:
     scripts/tarcv_bringup.service (TB3+LDS-02+SLAM/Nav2 — bringup_ros.sh 실행)
     scripts/ugv_engine.service    (엔진 — bringup 이후, 비정상 종료 시 재기동)
     각 파일 머리말의 설치 절차 참고 (경로·계정 수정 → cp → enable)

[운용자 PC]  — RPi4 판과 동일 (README 해당 절 참고)
  c2_server(:8000) → vision_server(:8001) → media_server(:8889/:8888) → frontend(:5173)
```

`bringup_ros.sh` 기본은 지도 생성용 `TARCV_NAV_MODE=mapping`이다. 저장 지도 기반
PATROL은 `TARCV_NAV_MODE=localization`과 실제 `TARCV_MAP_YAML`을 지정해 기동해야
하며, 이 경우 map_server+AMCL+Nav2가 함께 올라온다.

## 미확정·실기 검증 항목

`ugv_engine/docs/TODO.md` 참고 — 보조배터리·트리거 케이블 실물 확보, 배터리
전압→% 경계 실측, WEAPON 데이터셋(→ `TARC-V_model_training`), PyInstaller rclpy
검증, WebRTC 지연.
