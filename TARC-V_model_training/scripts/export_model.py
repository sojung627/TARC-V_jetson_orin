"""학습 산출물 배포 변환 — ONNX export (로드맵 T6).

    py scripts/export_model.py --checkpoint runs/rfdetr/checkpoint_best_total.pth

출력: runs/rfdetr/export/ 의 ONNX — 배치 후:
  · inference_onnx.py로 실제 입출력 계약을 검사하고 PyTorch 결과와 비교
  · 검증된 decoder만 vision_server/ugv_engine에 이식
  · Jetson 온보드: ONNX를 기체로 옮겨 TensorRT 변환(추가 최적화):
        trtexec --onnx=model.onnx --saveEngine=model.engine --fp16
    (Orin에서 실행 — trtexec는 JetPack 동봉)

※rfdetr export API는 버전에 따라 시그니처가 다르다 — 실패 시 안내 출력.
"""
import argparse
import os
import sys

import yaml

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT_DIR, "configs", "training.yaml")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True)
    args = parser.parse_args()

    checkpoint = os.path.abspath(args.checkpoint)
    if not os.path.isfile(checkpoint):
        print(f"[FAIL] 학습 체크포인트 없음: {checkpoint}")
        return 1

    with open(CONFIG_PATH, encoding="utf-8") as stream:
        config = yaml.safe_load(stream)
    variant = config["train"]["variant"]

    import rfdetr
    class_name = {
        "base": "RFDETRBase", "nano": "RFDETRNano",
        "small": "RFDETRSmall", "medium": "RFDETRMedium",
    }.get(variant)
    if not class_name or not hasattr(rfdetr, class_name):
        print(f"[FAIL] 현재 rfdetr에 학습 variant 클래스 없음: {variant}")
        return 1

    model = getattr(rfdetr, class_name)(pretrain_weights=checkpoint)
    output_dir = os.path.join(ROOT_DIR, config["paths"]["output_dir"], "export")
    os.makedirs(output_dir, exist_ok=True)
    try:
        model.export(format="onnx", output_dir=output_dir)
    except (TypeError, ValueError) as exc:
        print(f"[FAIL] export API/설정 오류: {exc} — 설치된 rfdetr 버전 문서 확인")
        return 1
    print(f"[DONE] ONNX export 완료: {output_dir}")
    print("[NEXT] inference_onnx.py로 실제 입출력 계약 확인 후 decoder 구현")
    return 0


if __name__ == "__main__":
    sys.exit(main())
