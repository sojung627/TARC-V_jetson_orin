# TARC-V — Jetson Orin Nano Developer Kit 판

> 자율 정찰 UGV (기획서: TARC-V_기획서_초안.md 기준 구현, 2026-08-14 구축)
> 자매판: `TARC-V_rpi4` — **코드는 동일**, config·설치 스크립트·문서만 다르다.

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
- **전원**: 모터·라이다 부하 시 5V 서플라이 여유 확보 (MAXN 모드 전력 주의).

## 설치·실행 순서

```
[기체 Jetson]
  1. JetPack 6.x 플래시 → ROS 2 Humble + slam-toolbox + navigation2 설치
  2. cd ugv_engine && ./scripts/setup_linux.sh
  3. ./scripts/run_linux.sh --debug                          # 개발 실행
  4. ./scripts/run_linux.sh --config configs/config_onboard.yaml   # 온보드 추론판
  5. ./scripts/make_executable.sh                            # 단일 실행파일 ./run
  6. systemd 등록 — scripts/ugv_engine.service 참고 (부팅 자동 기동·재기동)

[운용자 PC]  — RPi4 판과 동일 (README 해당 절 참고)
  c2_server(:8000) → vision_server(:8001) → media_server(:8889/:8888) → frontend(:5173)
```

## 미확정·실기 검증 항목

`ugv_engine/docs/TODO.md` 참고 — 배터리 회로·모터 드라이버·LiDAR 기종,
WEAPON 데이터셋(→ `TARC-V_model_training`), PyInstaller rclpy 검증, WebRTC 지연.
