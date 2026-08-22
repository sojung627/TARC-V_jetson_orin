"""모델 파일 부재가 vision_server 전체 기동 실패로 번지지 않는지 확인."""
from src.inference.object_detector import ObjectDetector


def test_missing_yolo_weight_disables_only_detector(tmp_path):
    detector = ObjectDetector({"inference": {
        "backend": "ultralytics",
        "model_path": str(tmp_path / "yolov8n.pt"),
        "device": "cpu",
        "class_map": {"person": "PERSON"},
    }})
    assert not detector.load()
    assert not detector.is_loaded
    assert detector.detect(object()) == []
