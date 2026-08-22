"""저조도 슬라이스 평가 — 밝기별 재현율 (로드맵 T4, 기획서 10.2 야간 리스크 대응).

    py scripts/evaluate_lowlight.py [--checkpoint runs/rfdetr/checkpoint_best_total.pth]

valid 셋을 HSV V 평균으로 밝음/어두움 두 슬라이스로 나누고, 각 슬라이스에서
GT 박스가 IoU>=0.5로 탐지에 매칭된 비율(재현율)을 클래스별로 출력한다.
전체 mAP는 학습 로그가 이미 주므로, 여기서는 **야간 취약도**만 따로 잰다 —
격차가 크면 T5(저조도 증강·데이터 보강)로 간다.
"""
import argparse
import json
import os
import sys

import yaml

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT_DIR, "configs", "training.yaml")


def iou(a, b):
    """[x, y, w, h] 두 박스의 IoU."""
    ax1, ay1, ax2, ay2 = a[0], a[1], a[0] + a[2], a[1] + a[3]
    bx1, by1, bx2, by2 = b[0], b[1], b[0] + b[2], b[1] + b[3]
    ix = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    iy = max(0.0, min(ay2, by2) - max(ay1, by1))
    inter = ix * iy
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True,
                        help="평가할 실제 학습 체크포인트")
    parser.add_argument("--conf", type=float, default=0.5)
    args = parser.parse_args()

    with open(CONFIG_PATH, encoding="utf-8") as f:
        config = yaml.safe_load(f)
    valid_dir = os.path.join(ROOT_DIR, config["paths"]["merged_dir"], "valid")
    iou_thr = config["evaluate"]["iou_threshold"]
    dark_thr = config["evaluate"]["dark_v_threshold"]
    class_names = {i + 1: n for i, n in enumerate(config["classes"])}

    import cv2
    import rfdetr
    if not os.path.isfile(args.checkpoint):
        print(f"[FAIL] 학습 체크포인트 없음: {args.checkpoint}")
        return 1
    class_name = {
        "base": "RFDETRBase", "nano": "RFDETRNano",
        "small": "RFDETRSmall", "medium": "RFDETRMedium",
    }.get(config["train"]["variant"])
    if not class_name or not hasattr(rfdetr, class_name):
        print(f"[FAIL] 현재 rfdetr에 평가 variant 클래스 없음: "
              f"{config['train']['variant']}")
        return 1
    model = getattr(rfdetr, class_name)(pretrain_weights=args.checkpoint)

    with open(os.path.join(valid_dir, "_annotations.coco.json"), encoding="utf-8") as f:
        coco = json.load(f)
    anns_by_image = {}
    for ann in coco["annotations"]:
        anns_by_image.setdefault(ann["image_id"], []).append(ann)

    # 슬라이스 × 클래스 → [매칭된 GT, 전체 GT]
    tally = {}
    for img in coco["images"]:
        path = os.path.join(valid_dir, img["file_name"])
        frame = cv2.imread(path)
        if frame is None:
            continue
        v_mean = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)[:, :, 2].mean()
        slice_name = "저조도" if v_mean < dark_thr else "주간"

        detections = model.predict(path, threshold=args.conf)
        pred = list(zip(detections.xyxy.tolist(), detections.class_id.tolist()))

        for ann in anns_by_image.get(img["id"], []):
            key = (slice_name, ann["category_id"])
            matched, total = tally.get(key, (0, 0))
            hit = any(
                cls + 1 == ann["category_id"] and iou(
                    ann["bbox"], [x1, y1, x2 - x1, y2 - y1]) >= iou_thr
                for (x1, y1, x2, y2), cls in pred)
            tally[key] = (matched + (1 if hit else 0), total + 1)

    print(f"\n[RESULT] 재현율 (IoU>={iou_thr}, conf>={args.conf}, "
          f"저조도 기준 V<{dark_thr})")
    for (slice_name, cat_id), (matched, total) in sorted(tally.items()):
        rate = matched / total * 100 if total else 0.0
        print(f"  {slice_name:>4s} · {class_names.get(cat_id, cat_id):<7s} : "
              f"{rate:5.1f}%  ({matched}/{total})")
    print("\n[JUDGE] 저조도-주간 격차가 크면 T5(저조도 증강·수집)로 (README 3절)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
