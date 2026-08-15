"""YOLOv8n 가중치 수령 — 온보드 추론(선택) 용 (기획서 3.1, 관제측과 공용 스크립트).

    python3 scripts/download_weights.py

⚠라이선스: yolov8n.pt(ultralytics)는 AGPL-3.0 — 코드공개 의무가 있어 상업
배포 전 정리가 필요하다. 자체 학습(Apache-2.0 경로)은 TARC-V_model_training
폴더 로드맵 참고 (2026-08-14 사용자 요구 — 코드공개 의무 없는 스택).
"""
import os
import sys
import urllib.request

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEIGHTS_URL = ("https://github.com/ultralytics/assets/releases/download/"
               "v8.2.0/yolov8n.pt")
DEST_PATH = os.path.join(ROOT_DIR, "models", "weights", "yolov8n.pt")


def main():
    if os.path.exists(DEST_PATH):
        print(f"[OK] 이미 존재: {DEST_PATH}")
        return 0
    os.makedirs(os.path.dirname(DEST_PATH), exist_ok=True)
    print(f"[INFO] 다운로드: {WEIGHTS_URL}")
    try:
        urllib.request.urlretrieve(WEIGHTS_URL, DEST_PATH)
    except Exception as exc:
        print(f"[FAIL] 다운로드 실패: {exc} — 브라우저로 받아 {DEST_PATH}에 두세요")
        return 1
    print(f"[DONE] 저장: {DEST_PATH} (AGPL 유의 — 파일 헤더 주석 참고)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
