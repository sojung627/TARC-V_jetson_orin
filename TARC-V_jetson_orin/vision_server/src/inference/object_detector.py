"""객체 탐지 추론 — ObjectDetector.detect(frame) -> list[Detection] (기획서 6.4).

백엔드 (config inference.backend):
  · ultralytics — YOLOv8n (PDF 확정 스택). ⚠AGPL-3.0: 코드공개 의무 — 상업
    배포 전 정리 필요 (TARC-V_model_training/README.md 라이선스 절)
  · onnx — 자체 학습 모델(Apache-2.0 경로). 실제 ONNX 계약과 PyTorch 결과를
    비교 검증한 decoder가 아직 없어 명시적으로 unavailable 처리한다 (TODO)

Detection = {"label": ThreatType, "conf": float, "bbox": [x1,y1,x2,y2]}
클래스 매핑은 config inference.class_map — 하드코딩 금지.
"""
import logging
import os

logger = logging.getLogger("vision.inference")


class ObjectDetector:
    def __init__(self, config):
        inference_cfg = config["inference"]
        self._backend = inference_cfg.get("backend", "ultralytics")
        self._model_path = inference_cfg["model_path"]
        self._device = inference_cfg.get("device", "cpu")
        self._imgsz = inference_cfg.get("imgsz", 640)
        self._class_map = inference_cfg.get("class_map", {"person": "PERSON"})
        self._model = None

    @property
    def is_loaded(self):
        return self._model is not None

    def load(self):
        if not os.path.isfile(self._model_path):
            logger.error(
                "YOLO 가중치 파일 없음 — PERSON 탐지 비활성: %s "
                "(ugv_engine/scripts/download_weights.py 실행)",
                self._model_path,
            )
            return False
        if self._backend == "onnx":
            logger.error("onnx 백엔드는 자체 학습 완료 후 이식 예정 — "
                         "TARC-V_model_training/inference_onnx.py")
            return False
        try:
            from ultralytics import YOLO
        except ImportError:
            logger.error("ultralytics 미설치 — 추론 불가 (pip install ultralytics)")
            return False
        try:
            self._model = YOLO(self._model_path)
        except Exception:
            logger.exception("모델 로드 실패: %s", self._model_path)
            return False
        logger.info("탐지 모델 로드: %s (device=%s)", self._model_path, self._device)
        return True

    def detect(self, frame):
        """BGR 프레임 → 탐지 목록. class_map에 없는 라벨은 버린다."""
        if self._model is None:
            return []
        results = self._model.predict(
            frame, imgsz=self._imgsz, device=self._device, verbose=False)
        detections = []
        for result in results:
            names = result.names
            for box in result.boxes:
                label = names[int(box.cls[0])]
                threat = self._class_map.get(label)
                if threat is None:
                    continue
                x1, y1, x2, y2 = (float(v) for v in box.xyxy[0])
                detections.append({
                    "label": threat,
                    "conf": float(box.conf[0]),
                    "bbox": [x1, y1, x2, y2],
                })
        return detections
