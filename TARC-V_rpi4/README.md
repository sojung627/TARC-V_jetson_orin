# TARC-V — Raspberry Pi 4 (4GB) 판

> 자율 정찰 UGV (기획서: TARC-V_기획서_초안.md 기준 구현, 2026-08-14 구축)
> 자매판: `TARC-V_jetson_orin` — **코드는 동일**, config·설치 스크립트·문서만 다르다.

## 구성 (기획서 2.1 4계층 중 SW 전부)

| 폴더 | 계층 | 실행 위치 |
|---|---|---|
| `ugv_engine/` | 탑재 SW — 임무 상태기·항법·페일세이프·통신 | **기체(RPi4)** |
| `c2_server/` | 관제 백엔드 — REST·WS 브릿지·DB (Node.js) | 운용자 PC |
| `vision_server/` | 관제 추론 — YOLO·경보 승격 (FastAPI) | 운용자 PC |
| `frontend/` | C2 대시보드 — 지도·영상·상태·조이스틱 (React) | 운용자 PC |
| `media_server/` | 영상 전담 — WHIP 수신·WHEP/HLS 제공 (MediaMTX) + 시청 페이지 | 운용자 PC |

관제측 3종은 기체 하드웨어와 무관해 두 판의 내용이 같다 — 수정 시 양쪽 반영
(엔진+관제 동봉은 2026-08-14 사용자 선택: 자립 구성 우선).

## RPi4 판 특이사항

- **타깃**: Raspberry Pi 4 Model B 4GB · Ubuntu 22.04 LTS(arm64) · ROS 2 Humble
- **카메라**: USB(V4L2) 전제 — `config.yaml camera.device_id`
- **추론 2방식** (2026-08-14 사용자 결정 — "혹시 모르니 둘 다"):
  - `configs/config.yaml` — 통신판(기본): 탐지는 관제측 vision_server (PDF 확정)
  - `configs/config_onboard.yaml` — 온보드판: 기체 CPU 추론 ⚠4GB·CPU 한계로
    imgsz 320 · 1 FPS 수준 — 켜기 전 `scripts/benchmark.py` 실측 필수
- **빌드 주의**: PyInstaller 단일 실행파일 빌드는 4GB 램에서 스왑 확보 권장
  (`sudo fallocate -l 2G /swapfile …`). rclpy 번들 리스크는 기획서 5.3.

## 설치·실행 순서

```
[기체 RPi4]
  1. ROS 2 Humble + slam-toolbox + navigation2 설치 (setup_linux.sh 안내 출력)
  2. cd ugv_engine && ./scripts/setup_linux.sh
  3. ./scripts/run_linux.sh --debug        # 개발 실행 (미리보기 창)
  4. ./scripts/make_executable.sh          # 단일 실행파일 ./run 빌드 (기획서 5.1)
  5. systemd 등록 — scripts/ugv_engine.service 참고 (부팅 자동 기동·재기동)

[운용자 PC]
  1. cd c2_server && npm install && npm run init-db && npm start      # :8000
  2. cd vision_server && pip3 install -r requirements.txt
     && python3 main.py                                               # :8001
  3. cd media_server && ./run_media_server.sh          # :8889 WHIP/WHEP · :8888 HLS
  4. cd frontend && npm install && npm run dev                        # :5173
```

## 미확정·실기 검증 항목

`ugv_engine/docs/TODO.md` 참고 — 배터리 회로·모터 드라이버·LiDAR 기종,
WEAPON 데이터셋(→ `TARC-V_model_training`), PyInstaller rclpy 검증, WebRTC 지연.
