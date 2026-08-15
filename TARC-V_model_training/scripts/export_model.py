"""학습 산출물 배포 변환 — ONNX export (로드맵 T6).

    py scripts/export_model.py [--checkpoint runs/rfdetr/checkpoint_best_total.pth]

출력: runs/rfdetr/export/ 의 ONNX — 배치 후:
  · vision_server: models/에 복사, config inference.backend=onnx (이식은
    inference_onnx.py 검증본 기준 — vision_server object_detector TODO 참고)
  · Jetson 온보드: ONNX를 기체로 옮겨 TensorRT 변환(추가 최적화):
        trtexec --onnx=model.onnx --saveEngine=model.engine --fp16
    (Orin에서 실행 — trtexec는 JetPack 동봉)

※rfdetr export API는 버전에 따라 시그니처가 다르다 — 실패 시 안내 출력.
"""
import argparse
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default=None)
    args = parser.parse_args()

    from rfdetr import RFDETRBase
    model = (RFDETRBase(pretrain_weights=args.checkpoint) if args.checkpoint
             else RFDETRBase())
    try:
        model.export()   # 기본: output_dir 아래 ONNX 생성
    except TypeError:
        print("[WARN] export() 시그니처 상이 — rfdetr 문서 확인 "
              "(pip show rfdetr / https://github.com/roboflow/rf-detr)")
        return 1
    print("[DONE] ONNX export 완료 — inference_onnx.py로 검증 후 배포 (README T6)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
