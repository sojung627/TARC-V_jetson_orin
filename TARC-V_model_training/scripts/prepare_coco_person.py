"""COCO 2017 → PERSON 서브셋 추출 (로드맵 T2).

    py scripts/prepare_coco_person.py

입력: datasets/raw/coco2017/
    annotations/instances_train2017.json · instances_val2017.json
    train2017/ · val2017/  (이미지)
출력: datasets/merged/{train,valid}/ 에 이미지 복사 + _annotations.coco.json
    (카테고리는 최종 클래스 체계 — PERSON=1, WEAPON=2. 무기셋 병합 전 기반이 된다)

서브샘플: person이 든 이미지 중 max_*_images만 무작위 추출 — 전량(6.4만 장)은
디스크·학습 시간 대비 이득이 작다. 시드 고정으로 재현 가능.
"""
import json
import os
import random
import shutil
import sys

import yaml

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT_DIR, "configs", "training.yaml")
RANDOM_SEED = 42

SPLITS = (("train", "instances_train2017.json", "train2017", "max_train_images"),
          ("valid", "instances_val2017.json", "val2017", "max_valid_images"))


def final_categories(config):
    return [{"id": i + 1, "name": name, "supercategory": "tarc-v"}
            for i, name in enumerate(config["classes"])]


def main():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        config = yaml.safe_load(f)
    coco_dir = os.path.join(ROOT_DIR, config["paths"]["coco_dir"])
    merged_dir = os.path.join(ROOT_DIR, config["paths"]["merged_dir"])
    person_id = config["classes"].index("PERSON") + 1
    random.seed(RANDOM_SEED)

    for split, ann_name, img_dir_name, max_key in SPLITS:
        ann_path = os.path.join(coco_dir, "annotations", ann_name)
        img_dir = os.path.join(coco_dir, img_dir_name)
        if not os.path.exists(ann_path):
            print(f"[FAIL] 없음: {ann_path} — COCO 2017을 datasets/raw/coco2017에 두세요"
                  " (README 4절)")
            return 1

        print(f"[INFO] {split}: {ann_name} 로드 중 (수백 MB — 시간 소요)...")
        with open(ann_path, encoding="utf-8") as f:
            coco = json.load(f)

        # COCO의 person 카테고리 id 찾기 → 해당 어노테이션만
        coco_person_id = next(c["id"] for c in coco["categories"]
                              if c["name"] == "person")
        anns_by_image = {}
        for ann in coco["annotations"]:
            if ann["category_id"] == coco_person_id and not ann.get("iscrowd", 0):
                anns_by_image.setdefault(ann["image_id"], []).append(ann)

        image_ids = list(anns_by_image.keys())
        random.shuffle(image_ids)
        limit = config["prepare_coco_person"][max_key]
        image_ids = set(image_ids[:limit])
        images = [img for img in coco["images"] if img["id"] in image_ids]

        out_dir = os.path.join(merged_dir, split)
        os.makedirs(out_dir, exist_ok=True)
        out_anns = []
        ann_id = 1
        for img in images:
            src = os.path.join(img_dir, img["file_name"])
            if not os.path.exists(src):
                continue
            shutil.copy2(src, os.path.join(out_dir, img["file_name"]))
            for ann in anns_by_image[img["id"]]:
                out_anns.append({
                    "id": ann_id, "image_id": img["id"], "category_id": person_id,
                    "bbox": ann["bbox"], "area": ann["area"], "iscrowd": 0,
                })
                ann_id += 1

        out = {"images": images, "annotations": out_anns,
               "categories": final_categories(config)}
        with open(os.path.join(out_dir, "_annotations.coco.json"), "w",
                  encoding="utf-8") as f:
            json.dump(out, f)
        print(f"[DONE] {split}: 이미지 {len(images)}장 · person 박스 {len(out_anns)}개"
              f" -> {out_dir}")
    print("[NEXT] 무기 셋을 datasets/raw/에 두고 merge_coco_datasets.py 실행")
    return 0


if __name__ == "__main__":
    sys.exit(main())
