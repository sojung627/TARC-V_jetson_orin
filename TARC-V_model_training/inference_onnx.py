"""ONNX 계약 검사기 — 실제 산출물의 입출력 메타데이터를 먼저 기록한다.

    py inference_onnx.py --model runs/rfdetr/export/model.onnx

model.onnx가 없는 현재 단계에서 입력 크기, 출력 순서, 클래스 인덱스 또는
후처리를 추측하지 않는다. 이 검사 결과와 학습 classes 메타데이터를 확인한 뒤
검증된 decoder를 별도 구현하여 vision_server/ugv_engine에 이식한다.
"""
import argparse
import os
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    args = parser.parse_args()

    if not os.path.isfile(args.model):
        print(f"[FAIL] ONNX 모델 파일 없음: {args.model}")
        return 1

    import onnxruntime as ort
    session = ort.InferenceSession(args.model, providers=["CPUExecutionProvider"])
    print("[CHECK] providers:", session.get_providers())
    print("[CHECK] inputs:", [
        {"name": item.name, "shape": item.shape, "type": item.type}
        for item in session.get_inputs()
    ])
    print("[CHECK] outputs:", [
        {"name": item.name, "shape": item.shape, "type": item.type}
        for item in session.get_outputs()
    ])
    print("[STOP] 메타데이터 확인 완료. 실제 샘플과 PyTorch 결과의 수치 비교 전에는 "
          "ONNX 후처리를 확정하거나 배포하지 마세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
