"""RF-DETR 파인튜닝 — RTX 5080 (로드맵 T3, Apache-2.0 스택 — README 0절 근거).

    py scripts/train_rfdetr.py

전제: cu128 torch 설치(README 2절) + `pip install -r requirements.txt`
입력: datasets/merged/ (train/valid — prepare·merge 스크립트 산출)
출력: runs/rfdetr/ 에 체크포인트 — export_model.py가 ONNX로 변환한다.

※rfdetr 패키지는 버전에 따라 변형 클래스(Nano/Small/Medium) 가용 여부가
다르다 — configs/training.yaml train.variant로 고르고, 없으면 Base로 폴백.
"""
import os
import sys

import yaml

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT_DIR, "configs", "training.yaml")


def pick_model_class(variant):
    import rfdetr
    candidates = {
        "base": "RFDETRBase", "nano": "RFDETRNano",
        "small": "RFDETRSmall", "medium": "RFDETRMedium",
    }
    name = candidates.get(variant, "RFDETRBase")
    if not hasattr(rfdetr, name):
        print(f"[WARN] rfdetr에 {name} 없음(버전 차이) — RFDETRBase로 폴백")
        name = "RFDETRBase"
    return getattr(rfdetr, name)


def main():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        config = yaml.safe_load(f)
    train_cfg = config["train"]
    merged_dir = os.path.join(ROOT_DIR, config["paths"]["merged_dir"])
    output_dir = os.path.join(ROOT_DIR, config["paths"]["output_dir"])

    if not os.path.exists(os.path.join(merged_dir, "train", "_annotations.coco.json")):
        print("[FAIL] 학습 데이터 없음 — prepare_coco_person.py · merge_coco_datasets.py 먼저")
        return 1

    import torch
    if not torch.cuda.is_available():
        print("[FAIL] CUDA 불가 — RTX 5080은 cu128 빌드 torch 필요 (README 2절):")
        print("       pip install torch torchvision --index-url "
              "https://download.pytorch.org/whl/cu128")
        return 1
    print(f"[INFO] GPU: {torch.cuda.get_device_name(0)} · torch {torch.__version__}")

    model_class = pick_model_class(train_cfg["variant"])
    model = model_class()
    model.train(
        dataset_dir=merged_dir,
        epochs=train_cfg["epochs"],
        batch_size=train_cfg["batch_size"],
        grad_accum_steps=train_cfg["grad_accum_steps"],
        lr=train_cfg["lr"],
        output_dir=output_dir,
    )
    print(f"[DONE] 학습 완료 — 체크포인트: {output_dir}")
    print("[NEXT] py scripts/evaluate_lowlight.py  →  py scripts/export_model.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
