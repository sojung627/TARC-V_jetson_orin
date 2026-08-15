# TARC-V 탐지 모델 학습 — 로드맵 (기획서 11장 ④·⑤ 해소)

> 목적: PERSON/WEAPON 2클래스 탐지 모델을 **자체 학습**해 vision_server(관제측)와
> ugv_engine(온보드)의 탐지기를 채운다. 학습 장비: 집 PC **RTX 5080**.
> 요구(2026-08-14 사용자): 상업 이용 가능 · 코드공개 의무 없음 · 저작권 표시 최소.

## 0. 모델 선정 — 라이선스가 결정한다 ⚠

| 후보 | 라이선스 | 판정 |
|---|---|---|
| YOLOv8n (ultralytics) — **PDF 확정 스택** | **AGPL-3.0** | ✖ 코드공개 의무 — 요구와 정면 충돌. 상용 라이선스 구매 시에만 가능 |
| YOLOv9 / v10 / v11 계열 | GPL/AGPL | ✖ 동일 문제 |
| **RF-DETR (Roboflow)** | **Apache-2.0** | ✔ **1순위** — pip 한 줄, 최신 PyTorch(=5080 필수)와 호환, ONNX/TensorRT export, 소형(Nano/Small) 변형 제공 |
| YOLOX (Megvii) | Apache-2.0 | ✔ 2순위 — 오래 검증됐지만 코드베이스가 낡아 최신 torch에서 손질 필요 가능 |
| RTMDet (OpenMMLab) | Apache-2.0 | △ 성능 좋으나 Windows에서 mmcv 설치 부담 큼 |
| D-FINE | Apache-2.0 | ✔ 대안 — 정확도 우수, 도구 성숙도는 RF-DETR보다 낮음 |

- Apache-2.0도 **라이선스 사본·고지 유지 의무는 있다**(문서에 한 줄 수준) —
  "표시 의무 완전 무"는 CC0/퍼블릭도메인뿐이며 실용 모델 중엔 없다.
  코드공개 의무가 없다는 것이 핵심 차이다.
- ⚠기획서(PDF ✅)는 YOLOv8n 확정 — 본 폴더는 RF-DETR 경로로 만든다.
  **교수/PDF 원본과 대조 확인 필요** (ugv_engine/docs/TODO.md 라이선스 항목).

## 1. 데이터셋 — 후보와 라이선스 현실

**PERSON (사람)**

| 데이터셋 | 라이선스 | 비고 |
|---|---|---|
| COCO 2017 (person만 추출) | 어노테이션 CC BY 4.0 · 이미지는 Flickr 개별 | 실무 표준. 학습 이용 통용 — 데이터 **재배포**만 주의 |
| Open Images V7 (Person) | 어노테이션 CC BY 4.0 · 이미지 CC BY 2.0 | 대규모 보강용 — 저작자 표시 필요 |
| CrowdHuman | **비상업 연구용** | ✖ 제외 (요구와 충돌) |

**WEAPON (무기)** — 완전 깨끗한 대형 공개셋은 사실상 없다:

| 출처 | 라이선스 | 비고 |
|---|---|---|
| Roboflow Universe (gun/pistol/knife 검색) | **데이터셋별 상이** — CC0·CC BY·비상업 혼재 | 필터에서 **Public Domain/CC0만 선별** 병합. 받을 때마다 라이선스 페이지 캡처 보관 |
| Univ. of Granada 권총 데이터셋 (Olmos et al.) | 학술 공개 — 상업 조건 불명확 | 사용 전 원저자 확인 필요 |
| **자체 수집** (에어소프트/모형총 + 실기 카메라 각도) | 자체 소유 ✔ | **최종 품질을 결정하는 핵심** — GOP 시나리오(소총·CCTV 각도·야간)에 맞는 공개셋은 없다 |
| 합성 데이터 (3D 렌더/게임엔진) | 자체 생성 ✔ | 야간·희귀 각도 보강 |

라이선스 실무 정리: 데이터셋 라이선스는 1차적으로 **데이터 재배포**를 구속한다.
학습된 가중치의 지위는 회색지대이나, 데이터 원본을 배포하지 않고 가중치만 쓰는
현재 계획은 통상 위험이 낮다. CC BY 계열은 보고서/문서에 출처 한 줄이면 족하다.

## 2. RTX 5080 환경 주의 ⚠

Blackwell(sm_120)은 **CUDA 12.8+ 빌드 PyTorch(2.7 이상)**가 필요하다 —
구버전 torch는 "no kernel image available" 오류가 난다:

```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
pip install -r requirements.txt
```

## 3. 로드맵 (단계별 완료 조건)

| 단계 | 내용 | 완료 조건 |
|---|---|---|
| T1 환경 | cu128 torch + rfdetr 설치, GPU 인식 확인 | `python -c "import torch; print(torch.cuda.get_device_name())"` |
| T2 데이터 | COCO person 추출(`prepare_coco_person.py`) + 무기셋 선별 병합(`merge_coco_datasets.py`) | merged/에 train/valid COCO 포맷 완성, 클래스 2종(PERSON·WEAPON) |
| T3 베이스라인 | RF-DETR 파인튜닝(`train_rfdetr.py`) | valid mAP50 기록 (수치 자체보다 기준선 확보) |
| T4 평가 | 저조도 슬라이스 평가(`evaluate_lowlight.py`) — 기획서 야간 리스크(10.2) 대응 | 밝은/어두운 슬라이스 재현율 격차 수치화 |
| T5 개선 | 저조도 증강(감마·노이즈)·자체 수집분 추가 재학습 | 야간 슬라이스 재현율 개선 확인 |
| T6 배포 | ONNX export(`export_model.py`) → vision_server/엔진 onnx 백엔드 이식, Jetson은 TensorRT 변환 | `inference_onnx.py`로 검증 후 두 폴더의 detector에 이식 |
| T7 실기 루프 | 운용 중 Alerts 스냅샷(image_url — 기획서 7.1 증거 보존)을 오탐/미탐 재라벨 → 재학습 | 실기 오탐률 하강 추세 |

주간 침입자 탐지율 ≥90%(기획서 10.3 KPI)가 최종 판정 기준 — Phase 4 실기 실측.

## 4. 폴더 구성

```
configs/training.yaml        # 클래스·경로·하이퍼파라미터 단일 출처
scripts/prepare_coco_person.py   # COCO → PERSON 서브셋 (COCO 포맷 유지)
scripts/merge_coco_datasets.py   # 여러 COCO 포맷 셋 병합 + 라벨→클래스 매핑
scripts/train_rfdetr.py          # RF-DETR 파인튜닝 (RTX 5080)
scripts/evaluate_lowlight.py     # 밝기 슬라이스별 재현율 평가
scripts/export_model.py          # ONNX export (+ Jetson TensorRT 안내)
inference_onnx.py                # 산출물 검증용 추론 참조 구현 (이식 원본)
datasets/raw/                    # 받은 원본 셋 (셋별 하위 폴더)
datasets/merged/                 # 병합 결과 (train/valid — 학습 입력)
runs/                            # 학습 산출물
```

데이터셋 폴더 규약: Roboflow COCO 포맷 —
`{셋이름}/{train|valid|test}/_annotations.coco.json` + 이미지들.
COCO 2017 원본은 https://cocodataset.org 에서 train2017/val2017 + annotations를
받아 `datasets/raw/coco2017/`에 두면 prepare 스크립트가 서브셋을 만든다.
