"""여러 COCO 포맷 데이터셋 병합 + 라벨 매핑 (로드맵 T2).

    py scripts/merge_coco_datasets.py

입력: datasets/raw/{셋이름}/{train|valid|test}/_annotations.coco.json (Roboflow 포맷)
    · test 스플릿은 valid로 합친다
출력: datasets/merged/{train,valid}/ 에 이미지 복사 + 어노테이션 병합
    (prepare_coco_person.py 결과 위에 누적 — 무기셋을 나중에 부어도 된다)

라벨 매핑: configs/training.yaml label_aliases — 원천 카테고리명(소문자)을 최종
클래스(PERSON/WEAPON)로 바꾼다. 매핑에 없는 라벨은 버린다(경고 집계 출력).
이미지/어노테이션 id는 전역 재발급 — 셋 간 충돌 방지. 파일명은 셋이름 접두어.
"""
import json
import os
import shutil
import sys

import yaml

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT_DIR, "configs", "training.yaml")

SPLIT_MAP = {"train": "train", "valid": "valid", "test": "valid"}


def load_merged(out_dir, categories):
    path = os.path.join(out_dir, "_annotations.coco.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"images": [], "annotations": [], "categories": categories}


def main():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        config = yaml.safe_load(f)
    raw_dir = os.path.join(ROOT_DIR, config["paths"]["raw_dir"])
    merged_dir = os.path.join(ROOT_DIR, config["paths"]["merged_dir"])
    aliases = {k.lower(): v for k, v in config["label_aliases"].items()}
    class_ids = {name: i + 1 for i, name in enumerate(config["classes"])}
    categories = [{"id": cid, "name": name, "supercategory": "tarc-v"}
                  for name, cid in class_ids.items()]

    dataset_names = [d for d in sorted(os.listdir(raw_dir))
                     if os.path.isdir(os.path.join(raw_dir, d)) and d != "coco2017"]
    if not dataset_names:
        print("[FAIL] datasets/raw/ 에 병합할 셋이 없다 — README 1절(무기셋 선별) 참고")
        return 1

    dropped_labels = {}
    for name in dataset_names:
        for src_split, dst_split in SPLIT_MAP.items():
            ann_path = os.path.join(raw_dir, name, src_split, "_annotations.coco.json")
            if not os.path.exists(ann_path):
                continue
            with open(ann_path, encoding="utf-8") as f:
                src = json.load(f)
            out_dir = os.path.join(merged_dir, dst_split)
            os.makedirs(out_dir, exist_ok=True)
            merged = load_merged(out_dir, categories)

            next_img_id = max((i["id"] for i in merged["images"]), default=0) + 1
            next_ann_id = max((a["id"] for a in merged["annotations"]), default=0) + 1
            cat_lookup = {}   # 원천 category_id -> 최종 category_id
            for cat in src["categories"]:
                target = aliases.get(cat["name"].lower())
                if target:
                    cat_lookup[cat["id"]] = class_ids[target]
                else:
                    dropped_labels[cat["name"]] = dropped_labels.get(cat["name"], 0) + 1

            img_id_map = {}
            for img in src["images"]:
                src_file = os.path.join(raw_dir, name, src_split, img["file_name"])
                if not os.path.exists(src_file):
                    continue
                new_name = f"{name}_{img['file_name']}"
                shutil.copy2(src_file, os.path.join(out_dir, new_name))
                img_id_map[img["id"]] = next_img_id
                merged["images"].append({**img, "id": next_img_id,
                                         "file_name": new_name})
                next_img_id += 1

            kept = 0
            for ann in src["annotations"]:
                cat_id = cat_lookup.get(ann["category_id"])
                img_id = img_id_map.get(ann["image_id"])
                if cat_id is None or img_id is None:
                    continue
                merged["annotations"].append({
                    "id": next_ann_id, "image_id": img_id, "category_id": cat_id,
                    "bbox": ann["bbox"], "area": ann.get("area", 0), "iscrowd": 0,
                })
                next_ann_id += 1
                kept += 1

            with open(os.path.join(out_dir, "_annotations.coco.json"), "w",
                      encoding="utf-8") as f:
                json.dump(merged, f)
            print(f"[DONE] {name}/{src_split} -> {dst_split}: "
                  f"이미지 {len(img_id_map)}장 · 박스 {kept}개 병합")

    if dropped_labels:
        print(f"[WARN] 매핑 없어 버린 라벨: {dropped_labels} — 필요하면 "
              f"configs/training.yaml label_aliases에 추가")
    print("[NEXT] py scripts/train_rfdetr.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
