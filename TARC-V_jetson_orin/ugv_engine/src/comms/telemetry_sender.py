"""텔레메트리 WS 송신 — 위치(odom)·상태·배터리 (기획서 8.2 ws://server/telemetry).

telemetry_hz 주기로 state_provider()가 만든 dict를 JSON 송신한다. 재접속 루프
내장 — 링크가 끊겨도 스레드는 살아서 계속 재접속을 시도하고, is_link_ok가
페일세이프(FailsafeMonitor)의 링크 관측이 된다.

경보 송신(온보드 추론 시)도 이 채널을 탄다 — send_alert() (docs/코드설명서.md
🔷 신설: PDF에 온보드 경보 경로가 없어 telemetry 채널에 type 필드로 실어 보낸다).
"""
import json
import queue
import threading
import time

from src.utils.logger import get_logger

logger = get_logger("comms")

RECONNECT_INTERVAL_SEC = 2.0
WS_TIMEOUT_SEC = 3.0


class TelemetrySender:
    """telemetry WS 클라이언트 스레드 — send_state 주기 송신 + 재접속 루프."""

    def __init__(self, config, state_provider):
        comms_cfg = config["comms"]
        self._url = f"ws://{comms_cfg['c2_host']}:{comms_cfg['c2_port']}/telemetry"
        self._interval_sec = 1.0 / comms_cfg["telemetry_hz"]
        self._state_provider = state_provider   # fn() -> dict (JSON 직렬화 가능)
        self._out_queue = queue.Queue(maxsize=100)   # 경보 등 비주기 메시지
        self._thread = None
        self.is_running = False
        self.is_link_ok = False   # 페일세이프의 링크 관측 접점

    def start(self):
        self.is_running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def send_alert(self, alert_event):
        """온보드 추론 경보를 큐에 싣는다 — 다음 송신 주기에 나간다."""
        try:
            self._out_queue.put_nowait({"type": "alert", **alert_event})
        except queue.Full:
            logger.warning("경보 큐 가득 — 오래된 경보 유실 가능")

    def _run(self):
        try:
            import websocket
        except ImportError:
            logger.error("websocket-client 미설치 — 텔레메트리 불가 "
                         "(pip install websocket-client)")
            return
        while self.is_running:
            ws = None
            try:
                ws = websocket.create_connection(self._url, timeout=WS_TIMEOUT_SEC)
                self.is_link_ok = True
                logger.info("telemetry 연결: %s", self._url)
                self._send_loop(ws)
            except Exception as exc:
                if self.is_link_ok:   # 연결돼 있다가 끊긴 시점만 경고
                    logger.warning("telemetry 링크 끊김: %s", exc)
                self.is_link_ok = False
            finally:
                if ws is not None:
                    try:
                        ws.close()
                    except Exception:
                        pass
            # 재접속 대기 — stop()이 즉시 먹히게 잘게 쪼개 잔다
            deadline = time.monotonic() + RECONNECT_INTERVAL_SEC
            while self.is_running and time.monotonic() < deadline:
                time.sleep(0.1)

    def _send_loop(self, ws):
        """연결 유지 중 송신 루프 — 주기 상태 + 큐(경보)."""
        while self.is_running:
            started = time.monotonic()
            state = self._state_provider()
            ws.send(json.dumps({"type": "telemetry", **state}, ensure_ascii=False))
            while not self._out_queue.empty():
                ws.send(json.dumps(self._out_queue.get_nowait(), ensure_ascii=False))
            elapsed = time.monotonic() - started
            time.sleep(max(0.0, self._interval_sec - elapsed))

    def stop(self):
        self.is_running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
