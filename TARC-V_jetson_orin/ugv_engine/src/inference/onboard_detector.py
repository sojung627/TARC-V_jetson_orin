"""온보드 객체 탐지 — 기체 자체 추론 (config_onboard.yaml 프리셋, 2026-08-14 결정).

기획 기본은 관제측 vision_server 추론(PDF 확정 — 기획서 2.1)이고, 이 모듈은
Wi-Fi 두절 중 탐지 공백(기획서 11장 ⑤)을 메우는 **선택 경로**다 —
config vision.onboard_enabled 로 켠다.

백엔드 (vision.backend):
  · ultralytics — YOLOv8n 등. ⚠라이선스: ultralytics는 AGPL-3.0(코드공개 의무)
    — 상업 배포 전 정리 필요 (docs/TODO.md, TARC-V_model_training/README.md)
  · onnx — 자체 학습 모델(Apache-2.0 계열, TARC-V_model_training에서 학습·export).
    출력 후처리가 모델 구조에 묶이므로 학습 완료 후 training 폴더의
    inference_onnx.py 검증본을 이쪽으로 이식한다 (TODO)

클래스 매핑: 모델 라벨 → ThreatType(PERSON/WEAPON, 기획서 6.2)은
config vision.class_map 이 정한다 — 코드 하드코딩 금지 원칙.
"""
from src.utils.logger import get_logger

logger = get_logger("inference")


class ThreatType:
    """DB Alerts.threat_type 열거값 (기획서 6.2)."""
    PERSON = "PERSON"
    WEAPON = "WEAPON"


class OnboardDetector:
    """온보드 추론기 — detect(frame) -> [{"label", "conf", "bbox"}]."""

    def __init__(self, config):
        vision_cfg = config["vision"]
        self._backend = vision_cfg.get("backend", "ultralytics")
        self._model_path = vision_cfg["model_path"]
        self._device = vision_cfg.get("device", "cpu")
        self._imgsz = vision_cfg.get("imgsz", 640)
        self._conf_threshold = vision_cfg.get("conf_threshold", 0.5)
        self._class_map = vision_cfg.get("class_map", {"person": ThreatType.PERSON})
        self._model = None
        self._onnx_session = None
        self._onnx_input_name = None

    def load(self):
        """모델 로드 — 실패 시 False (엔진 기동은 막지 않는다: 탐지만 꺼짐)."""
        if self._backend == "onnx":
            try:
                import onnxruntime as ort
            except ImportError:
                logger.error(
                    "onnxruntime 미설치 — ONNX 추론 불가 "
                    "(pip install onnxruntime)"
                )
                return False

            try:
                providers = ["CPUExecutionProvider"]

                if self._device == "cuda":
                    providers = [
                        "CUDAExecutionProvider",
                        "CPUExecutionProvider",
                    ]

                self._onnx_session = ort.InferenceSession(
                    self._model_path,
                    providers=providers,
                )
                self._onnx_input_name = (
                    self._onnx_session.get_inputs()[0].name
                )

            except Exception:
                logger.exception(
                    "ONNX 모델 로드 실패: %s",
                    self._model_path,
                )
                return False

            logger.info(
                "ONNX 모델 로드 완료: %s (device=%s)",
                self._model_path,
                self._device,
            )
            return True
        try:
            from ultralytics import YOLO
        except ImportError:
            logger.error("ultralytics 미설치 — 온보드 추론 불가 "
                         "(pip install ultralytics · AGPL 유의)")
            return False
        try:
            self._model = YOLO(self._model_path)
        except Exception:
            logger.exception("모델 로드 실패: %s (scripts/download_weights.py 먼저)",
                             self._model_path)
            return False
        logger.info("온보드 추론기 로드: %s (device=%s, imgsz=%d)",
                    self._model_path, self._device, self._imgsz)
        return True

    def detect(self, frame):
        """BGR 프레임 → 탐지 목록. class_map에 없는 라벨은 버린다."""
        if self._backend == "onnx":
            return self._detect_onnx(frame)

        if self._model is None:
            return []

        results = self._model.predict(
            frame,
            imgsz=self._imgsz,
            device=self._device,
            verbose=False,
        )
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

    def _detect_onnx(self, frame):
        import cv2
        import numpy as np

        if self._onnx_session is None:
            return []

        height, width = frame.shape[:2]
        resized = cv2.resize(frame, (self._imgsz, self._imgsz))
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        image = rgb.astype(np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        image = (image - mean) / std
        image = image.transpose(2, 0, 1)[None, ...]

        outputs = self._onnx_session.run(
            None,
            {self._onnx_input_name: image},
        )
        boxes = outputs[0][0]
        logits = outputs[1][0]
        scores = 1.0 / (1.0 + np.exp(-logits))
        class_names = list(self._class_map)
        detections = []

        for box, score_row in zip(boxes, scores):
            class_index = int(score_row.argmax())
            confidence = float(score_row[class_index])
            if confidence < self._conf_threshold:
                continue
            if class_index >= len(class_names):
                continue

            label = class_names[class_index]
            threat = self._class_map[label]
            center_x, center_y, box_width, box_height = box
            x1 = (center_x - box_width / 2) * width
            y1 = (center_y - box_height / 2) * height
            x2 = (center_x + box_width / 2) * width
            y2 = (center_y + box_height / 2) * height
            detections.append({
                "label": threat,
                "conf": confidence,
                "bbox": [x1, y1, x2, y2],
            })

        return detections
