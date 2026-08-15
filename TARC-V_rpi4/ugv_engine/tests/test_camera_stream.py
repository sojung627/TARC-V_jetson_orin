"""카메라 스트림 단위 테스트 — 가짜 캡처 주입 (kiosk 테스트 패턴 이식, 실카메라 불요)."""
import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")

from src.capture.camera_stream import CameraStream

CONFIG = {"camera": {"device_id": 0, "width_px": 64, "height_px": 48,
                     "recovery_timeout_sec": 0.5, "recovery_retry_sec": 0.1}}


class FakeCap:
    """cv2.VideoCapture 대역 — 순번이 박힌 프레임을 무한 공급."""

    def __init__(self):
        self.count = 0
        self.released = False

    def read(self):
        self.count += 1
        frame = np.full((48, 64, 3), self.count % 255, dtype=np.uint8)
        return True, frame

    def release(self):
        self.released = True


def test_capture_frame_returns_copy():
    camera = CameraStream(CONFIG, cap=FakeCap()).start()
    try:
        frame = camera.capture_frame()
        assert frame.shape == (48, 64, 3)
        frame[:] = 0   # 호출자가 프레임을 오염시켜도
        assert camera.capture_frame().max() > 0   # 내부 버퍼는 무사해야 한다
    finally:
        camera.stop()


def test_capture_new_frame_advances_seq():
    camera = CameraStream(CONFIG, cap=FakeCap()).start()
    try:
        _, seq1 = camera.capture_new_frame(0)
        _, seq2 = camera.capture_new_frame(seq1)
        assert seq2 > seq1   # 같은 프레임 중복 소비 없음 (기획서 3.2 프레임 채널 낭비 방지)
    finally:
        camera.stop()


def test_stop_releases_device():
    fake = FakeCap()
    camera = CameraStream(CONFIG, cap=fake).start()
    camera.stop()
    assert fake.released
