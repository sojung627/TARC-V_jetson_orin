"""명령 WS 수신 — 임무 명령·모드 전환·cmd_vel (기획서 8.2 ws://server/cmd_vel).

수신 메시지(JSON)의 type 필드로 콜백을 가른다 (기획서 8.3 본문 초안):
    {"type": "mission_start", "mission_id": 7, "mission_type": "PATROL", "map_id": 1,
     "waypoints": [[1, 0.0, 0.0], ...]}
    {"type": "mode_change", "mode": "CQB"}
    {"type": "cmd_vel", "linear_x": 0.3, "angular_z": -0.5}
type 없는 {"linear_x", "angular_z"}도 cmd_vel로 받는다 — PDF 8.3 원문 형태 호환.
재접속 루프 내장 — 콜백 등록: on_mission_start / on_mode_change / on_cmd_vel.
"""
import json
import threading
import time

from src.utils.logger import get_logger

logger = get_logger("comms")

RECONNECT_INTERVAL_SEC = 2.0
WS_TIMEOUT_SEC = 3.0


class CommandReceiver:
    """cmd_vel WS 클라이언트 스레드 — 명령 수신·콜백 분배."""

    def __init__(self, config):
        comms_cfg = config["comms"]
        self._url = f"ws://{comms_cfg['c2_host']}:{comms_cfg['c2_port']}/cmd_vel"
        self._callbacks = {"mission_start": [], "mode_change": [], "cmd_vel": []}
        self._thread = None
        self.is_running = False

    def on_mission_start(self, fn):
        """fn(mission_type, mission_id, map_id, waypoints)"""
        self._callbacks["mission_start"].append(fn)

    def on_mode_change(self, fn):
        """fn(mode)"""
        self._callbacks["mode_change"].append(fn)

    def on_cmd_vel(self, fn):
        """fn(linear_x_mps, angular_z_rps)"""
        self._callbacks["cmd_vel"].append(fn)

    def start(self):
        self.is_running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def _run(self):
        try:
            import websocket
        except ImportError:
            logger.error("websocket-client 미설치 — 명령 수신 불가")
            return
        while self.is_running:
            ws = None
            try:
                ws = websocket.create_connection(self._url, timeout=WS_TIMEOUT_SEC)
                logger.info("command 연결: %s", self._url)
                ws.settimeout(1.0)   # 수신 대기 중에도 stop()이 먹히게
                while self.is_running:
                    try:
                        raw = ws.recv()
                    except Exception as exc:
                        if "timed out" in str(exc).lower():
                            continue
                        raise
                    if raw:
                        self._dispatch(raw)
            except Exception as exc:
                logger.debug("command 링크 재접속 대기: %s", exc)
            finally:
                if ws is not None:
                    try:
                        ws.close()
                    except Exception:
                        pass
            deadline = time.monotonic() + RECONNECT_INTERVAL_SEC
            while self.is_running and time.monotonic() < deadline:
                time.sleep(0.1)

    def _dispatch(self, raw):
        """수신 메시지 파싱·콜백 분배 — 형식 오류는 로그만 남기고 버린다."""
        try:
            msg = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            logger.warning("명령 파싱 실패 — 무시: %.100s", raw)
            return
        msg_type = msg.get("type")
        if msg_type is None and "linear_x" in msg:
            msg_type = "cmd_vel"   # PDF 8.3 원문 형태 호환
        if msg_type == "cmd_vel":
            for fn in self._callbacks["cmd_vel"]:
                fn(float(msg.get("linear_x", 0.0)), float(msg.get("angular_z", 0.0)))
        elif msg_type == "mission_start":
            waypoints = [tuple(w) for w in msg.get("waypoints", [])]
            for fn in self._callbacks["mission_start"]:
                fn(msg.get("mission_type"), msg.get("mission_id"),
                   msg.get("map_id"), waypoints)
        elif msg_type == "mode_change":
            for fn in self._callbacks["mode_change"]:
                fn(msg.get("mode"))
        else:
            logger.warning("미지원 명령 type=%r — 무시", msg_type)

    def stop(self):
        self.is_running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
