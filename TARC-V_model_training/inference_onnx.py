"""ONNX 산출물 추론 참조 구현 — 검증 + 이식 원본 (로드맵 T6).

    py inference_onnx.py --model runs/rfdetr/export/inference_model.onnx --image test.jpg

역할: export_model.py 산출 ONNX가 학습 프레임워크 없이(onnxruntime만으로)
올바로 도는지 검증한다. 검증되면 이 파일의 OnnxDetector를
  · vision_server/src/inference/object_detector.py 의 onnx 백엔드
  · ugv_engine/src/inference/onboard_detector.py 의 onnx 백엔드
로 이식한다 (양 폴더 detector에 TODO 표시해 둠).

⚠전·후처리는 RF-DETR 기준 초안이다 — 입력 크기·정규화·출력 텐서 구성은
export된 모델에 묶이므로, 첫 실행에서 아래 [CHECK] 출력(입출력 이름·shape)을
보고 맞춘 뒤 확정할 것 (rfdetr 버전에 따라 다를 수 있다).
"""
import argparse
import sys

import cv2
import numpy as np

CLASS_NAMES = {1: "PERSON", 2: "WEAPON"}   # configs/training.yaml classes와 일치


class OnnxDetector:
    """onnxruntime 추론기 — detect(frame_bgr) -> [{"label","conf","bbox"}]."""

    def __init__(self, model_path, input_size=560, conf_threshold=0.5):
        import onnxruntime as ort
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        self._session = ort.InferenceSession(model_path, providers=providers)
        self._input_name = self._session.get_inputs()[0].name
        self._input_size = input_size
        self._conf_threshold = conf_threshold
        print("[CHECK] 입력:", [(i.name, i.shape) for i in self._session.get_inputs()])
        print("[CHECK] 출력:", [(o.name, o.shape) for o in self._session.get_outputs()])

    def _preprocess(self, frame_bgr):
        """리사이즈 + RGB + ImageNet 정규화 (RF-DETR 계열 기준 초안)."""
        size = self._input_size
        resized = cv2.resize(frame_bgr, (size, size))
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        normalized = (rgb - mean) / std
        return normalized.transpose(2, 0, 1)[None]   # NCHW

    def detect(self, frame_bgr):
        h, w = frame_bgr.shape[:2]
        outputs = self._session.run(None, {self._input_name: self._preprocess(frame_bgr)})
        # DETR 계열 기준: outputs = (boxes[1,N,4 cxcywh 정규화], logits[1,N,C])
        boxes, logits = outputs[0][0], outputs[1][0]
        scores = 1.0 / (1.0 + np.exp(-logits))   # sigmoid
        detections = []
        for box, score_row in zip(boxes, scores):
            class_idx = int(score_row.argmax())
            conf = float(score_row[class_idx])
            if conf < self._conf_threshold:
                continue
            label = CLASS_NAMES.get(class_idx)
            if label is None:
                continue
            cx, cy, bw, bh = box
            detections.append({
                "label": label, "conf": conf,
                "bbox": [(cx - bw / 2) * w, (cy - bh / 2) * h,
                         (cx + bw / 2) * w, (cy + bh / 2) * h],
            })
        return detections


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--conf", type=float, default=0.5)
    args = parser.parse_args()

    frame = cv2.imread(args.image)
    if frame is None:
        print(f"[FAIL] 이미지 로드 실패: {args.image}")
        return 1
    detector = OnnxDetector(args.model, conf_threshold=args.conf)
    detections = detector.detect(frame)
    print(f"[RESULT] 탐지 {len(detections)}건")
    for det in detections:
        print(f"  {det['label']} conf={det['conf']:.2f} bbox={det['bbox']}")
        x1, y1, x2, y2 = (int(v) for v in det["bbox"])
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 2)
    out_path = "inference_check.jpg"
    cv2.imwrite(out_path, frame)
    print(f"[DONE] 시각화 저장: {out_path} — 박스가 맞으면 전·후처리 확정, "
          f"틀어지면 [CHECK] 출력 기준으로 보정 (파일 상단 ⚠)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
