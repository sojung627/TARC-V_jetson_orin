"""PATROL 프레임 채널 — JPEG 저FPS 송신 → vision_server (기획서 3.1·8.3 신설 채널).

frame_send_fps 주기로 최신 프레임을 JPEG 인코딩해 vision_server의
ws://{c2_host}:{vision_port}/frames 로 보낸다. 바이너리 포맷(🔷 이 문서 정의):
    [4바이트 big-endian 헤더 길이][JSON 헤더(robot_id, ts)][JPEG 바이트]
vision_server가 같은 규약으로 푼다. PATROL 모드에서만 활성(set_active).
"""
import json
import struct
import threading
import time

from src.utils.logger import get_logger

logger = get_logger("comms")

RECONNECT_INTERVAL_SEC = 2.0
WS_TIMEOUT_SEC = 3.0


def pack_frame(robot_id, jpeg_bytes, ts=None):
    """프레임 채널 바이너리 패킹 — vision_server와 규약 공유 (단위 테스트 접점)."""
    header = json.dumps({
        "robot_id": robot_id,
        "ts": ts if ts is not None else time.time(),
    }).encode("utf-8")
    return struct.pack(">I", len(header)) + header + jpeg_bytes


class FrameSender:
    """프레임 송신 스레드 — PATROL 중에만 send 루프가 돈다."""

    def __init__(self, config, frame_provider):
        comms_cfg = config["comms"]
        self._url = f"ws://{comms_cfg['c2_host']}:{comms_cfg['vision_port']}/frames"
        self._interval_sec = 1.0 / comms_cfg["frame_send_fps"]
        self._jpeg_quality = comms_cfg["jpeg_quality"]
        self._robot_id = config["robot"]["robot_id"]
        self._frame_provider = frame_provider   # fn() -> BGR ndarray | None
        self._thread = None
        self.is_running = False
        self._is_active = False
        self.connection_status = "disconnected"
        self.last_connected_at = None
        self.reconnect_count = 0
        self.last_error = None

    def set_active(self, active):
        """PATROL 진입/이탈 시 상태기가 켜고 끈다."""
        if active and not self._is_active:
            logger.info("프레임 채널 활성 — %s (%.0f FPS)",
                        self._url, 1.0 / self._interval_sec)
        self._is_active = active

    def start(self):
        self.is_running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def _run(self):
        try:
            import websocket
        except ImportError:
            self.connection_status = "unavailable"
            self.last_error = "websocket-client 미설치"
            logger.error("websocket-client 미설치 — 프레임 채널 불가")
            return
        import cv2
        while self.is_running:
            if not self._is_active:
                time.sleep(0.2)
                continue
            ws = None
            try:
                self.connection_status = "connecting"
                self.reconnect_count += 1
                ws = websocket.create_connection(self._url, timeout=WS_TIMEOUT_SEC)
                self.connection_status = "connected"
                self.last_connected_at = time.time()
                self.last_error = None
                logger.info("frames 연결: %s", self._url)
                while self.is_running and self._is_active:
                    started = time.monotonic()
                    frame = self._frame_provider()
                    if frame is not None:
                        ok, jpeg = cv2.imencode(
                            ".jpg", frame,
                            [cv2.IMWRITE_JPEG_QUALITY, self._jpeg_quality])
                        if ok:
                            ws.send_binary(pack_frame(self._robot_id, jpeg.tobytes()))
                    elapsed = time.monotonic() - started
                    time.sleep(max(0.0, self._interval_sec - elapsed))
            except Exception as exc:
                self.last_error = str(exc)
                self.connection_status = "reconnecting"
                logger.warning("frames 링크 오류 (재접속 예정): %s", exc)
            finally:
                if ws is not None:
                    try:
                        ws.close()
                    except Exception:
                        pass
            deadline = time.monotonic() + RECONNECT_INTERVAL_SEC
            while self.is_running and time.monotonic() < deadline:
                time.sleep(0.1)

    def stop(self):
        self.is_running = False
        self.connection_status = "stopped"
        if self._thread is not None:
            self._thread.join(timeout=2.0)
