"""capture 모듈 — 카메라 프레임 실시간 캡처 (기획서 3.1, gesture_kiosk 이식).

캡처는 전용 스레드에서 돌고, capture_frame()은 항상 최신 프레임을 돌려준다 —
소비자(프레임 채널·WebRTC·미리보기)가 느려도 오래된 프레임이 쌓이지 않는다.

런타임 자동 복구(kiosk 검증 구조): 무인 기체에서 USB 탈락·드라이버 멈춤이
조용한 정지가 되면 사고다 — 프레임이 recovery_timeout_sec 동안 안 오면 장치를
닫고 재연결될 때까지 계속 다시 연다.

백엔드(기획서 5.2 — 윈도우 MSMF 분기 제거):
  · camera.gst_pipeline 이 비어 있으면 → V4L2 장치 번호(camera.device_id)
  · 채워져 있으면 → GStreamer 파이프라인 문자열 (Jetson CSI 카메라 경로)
비리눅스(개발 PC)는 OpenCV 기본 백엔드 폴백 — 실기 경로 아님.
"""
import sys
import threading
import time

import cv2

from src.utils.logger import get_logger
from src.utils.metrics import FpsMeter

logger = get_logger("capture")

FIRST_FRAME_TIMEOUT_SEC = 5.0
NEW_FRAME_TIMEOUT_SEC = 1.0   # 새 프레임 대기 한도 — 멈칫 시 기존 프레임으로 진행


def init_camera(config, device_id=None):
    """config 기준으로 카메라 장치를 열어 cv2.VideoCapture를 돌려준다."""
    gst_pipeline = config["camera"].get("gst_pipeline") or ""
    if gst_pipeline:
        cap = cv2.VideoCapture(gst_pipeline, cv2.CAP_GSTREAMER)
        if not cap.isOpened():
            raise RuntimeError("GStreamer 파이프라인을 열 수 없습니다 — "
                               "config camera.gst_pipeline 확인")
        _log_camera_negotiation(cap, config, "gst")
        return cap

    if device_id is None:
        device_id = config["camera"]["device_id"]
    if sys.platform.startswith("linux"):
        cap = cv2.VideoCapture(device_id, cv2.CAP_V4L2)
    else:
        cap = cv2.VideoCapture(device_id)   # 개발 PC 폴백 — 실기는 리눅스 전제
    if not cap.isOpened():
        raise RuntimeError(f"카메라(device_id={device_id})를 열 수 없습니다")
    # 무압축(YUY2) 720p는 USB 대역폭 한계로 ~5 FPS에 묶인다 — MJPG 기본 (kiosk 실측)
    fourcc = config["camera"].get("fourcc", "mjpg")
    if fourcc and fourcc != "auto":
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fourcc.upper()))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, config["camera"]["width_px"])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config["camera"]["height_px"])
    _log_camera_negotiation(cap, config, device_id)
    return cap


def _log_camera_negotiation(cap, config, device_id):
    """어떤 카메라가 어떤 조건으로 열렸는지 기록 — 기기별 실기 로그의 증거용.

    요청값과 협상값이 다르면(예: YUY2 5 FPS 함정) 여기서 바로 드러난다.
    """
    fourcc_int = int(cap.get(cv2.CAP_PROP_FOURCC))
    fourcc_text = "".join(chr((fourcc_int >> 8 * i) & 0xFF) for i in range(4)).strip() or "?"
    try:
        backend_label = cap.getBackendName()
    except cv2.error:
        backend_label = "?"
    logger.info(
        "카메라 협상 결과: device=%s · 기종(config)=%s · 백엔드=%s · %dx%d @ %.0f FPS · 포맷=%s",
        device_id,
        config["camera"].get("model", "미기록"),
        backend_label,
        int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        cap.get(cv2.CAP_PROP_FPS),
        fourcc_text,
    )


class CameraStream:
    """카메라 캡처 스레드. capture_frame()으로 최신 프레임(BGR)을 얻는다."""

    def __init__(self, config, device_id=None, cap=None):
        self._config = config
        self._device_id = (device_id if device_id is not None
                           else config["camera"]["device_id"])
        self._recovery_timeout_sec = config["camera"].get("recovery_timeout_sec", 3.0)
        self._recovery_retry_sec = config["camera"].get("recovery_retry_sec", 2.0)
        self._preopened_cap = cap   # 테스트가 가짜 캡처를 주입하는 접점
        self._cap = None
        self._frame = None
        self._frame_seq = 0
        self._frame_lock = threading.Lock()
        self._new_frame_condition = threading.Condition(self._frame_lock)
        self._thread = None
        self.is_running = False
        self.connection_status = "disconnected"
        self.last_connected_at = None
        self.reconnect_count = 0
        self.last_error = None
        self.fps_meter = FpsMeter()

    def start(self):
        try:
            self._cap = (self._preopened_cap if self._preopened_cap is not None
                         else init_camera(self._config, self._device_id))
        except Exception as exc:
            self.connection_status = "error"
            self.last_error = str(exc)
            logger.error("카메라 연결 실패 (device=%s): %s", self._device_id, exc)
            raise
        self.is_running = True
        self.connection_status = "connected"
        self.last_connected_at = time.time()
        self.last_error = None
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()
        logger.info("카메라 캡처 스레드 시작 (device=%s)", self._device_id)
        return self

    def _capture_loop(self):
        last_frame_sec = time.monotonic()
        while self.is_running:
            ret, frame = self._cap.read()
            if ret:
                self._publish_frame(frame)
                self.fps_meter.update()
                last_frame_sec = time.monotonic()
                continue
            # 읽기 실패 — 일시 멈칫과 끊김(USB 탈락)을 시간으로 구분
            if time.monotonic() - last_frame_sec < self._recovery_timeout_sec:
                time.sleep(0.1)
                continue
            self._recover_camera()
            last_frame_sec = time.monotonic()

    def _recover_camera(self):
        """카메라 자동 복구 — 핸들을 버리고 같은 장치를 재연결될 때까지 다시 연다."""
        logger.warning("카메라 응답 없음 %.0f초 — 자동 복구 시작 (device=%s)",
                       self._recovery_timeout_sec, self._device_id)
        self.connection_status = "reconnecting"
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        attempt_count = 0
        while self.is_running:
            deadline_sec = time.monotonic() + self._recovery_retry_sec
            while self.is_running and time.monotonic() < deadline_sec:
                time.sleep(0.1)   # 재시도 간격을 잘게 쪼개 stop()이 즉시 먹히게
            if not self.is_running:
                return
            attempt_count += 1
            try:
                self._cap = init_camera(self._config, self._device_id)
            except RuntimeError as exc:
                self.last_error = str(exc)
                if attempt_count % 10 == 1:   # 로그 폭주 방지
                    logger.warning("카메라 재연결 실패 %d회 — %.0f초 간격 재시도 중: %s",
                                   attempt_count, self._recovery_retry_sec, exc)
                continue
            self.reconnect_count += attempt_count
            self.connection_status = "connected"
            self.last_connected_at = time.time()
            self.last_error = None
            logger.info("카메라 자동 복구 성공 (재시도 %d회)", attempt_count)
            return

    def _publish_frame(self, frame):
        """새 프레임 게시 — 일련번호를 올리고 대기 중인 소비자를 깨운다 (테스트 접점)."""
        with self._new_frame_condition:
            self._frame = frame
            self._frame_seq += 1
            self._new_frame_condition.notify_all()

    def capture_frame(self):
        """최신 프레임(np.ndarray, BGR)을 돌려준다. 첫 프레임은 잠시 대기한다."""
        deadline_sec = time.monotonic() + FIRST_FRAME_TIMEOUT_SEC
        while True:
            with self._frame_lock:
                if self._frame is not None:
                    return self._frame.copy()
            if time.monotonic() > deadline_sec:
                raise RuntimeError("카메라에서 프레임을 받지 못했습니다 (연결/장치 확인)")
            time.sleep(0.01)

    def capture_new_frame(self, last_seq):
        """last_seq 이후의 새 프레임을 기다려 (frame, seq)로 돌려준다.

        소비 루프가 카메라보다 빠르면 같은 프레임을 두 번 처리하는 낭비가
        생긴다 — 새 프레임이 올 때까지 재운다. NEW_FRAME_TIMEOUT_SEC 안에 새
        프레임이 없으면(카메라 멈칫) 기존 프레임을 돌려줘 파이프라인 생존.
        """
        deadline_sec = time.monotonic() + NEW_FRAME_TIMEOUT_SEC
        with self._new_frame_condition:
            while self._frame_seq <= last_seq or self._frame is None:
                remaining_sec = deadline_sec - time.monotonic()
                if remaining_sec <= 0:
                    break
                self._new_frame_condition.wait(timeout=remaining_sec)
            if self._frame is None:
                raise RuntimeError("카메라에서 프레임을 받지 못했습니다 (연결/장치 확인)")
            return self._frame.copy(), self._frame_seq

    def stop(self):
        self.is_running = False
        self.connection_status = "stopped"
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        if self._cap is not None:
            self._cap.release()
