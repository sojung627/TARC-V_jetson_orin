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
import math
import threading
import time

from src.utils.logger import get_logger

logger = get_logger("comms")

RECONNECT_INTERVAL_SEC = 2.0
WS_TIMEOUT_SEC = 3.0
MISSION_TYPES = {"PATROL", "CQB"}
ROBOT_MODES = {"IDLE", "PATROL", "CQB", "RETURN", "ERROR"}


class CommandReceiver:
    """cmd_vel WS 클라이언트 스레드 — 명령 수신·콜백 분배."""

    def __init__(self, config):
        comms_cfg = config["comms"]
        self._url = f"ws://{comms_cfg['c2_host']}:{comms_cfg['c2_port']}/cmd_vel"
        self._callbacks = {"mission_start": [], "mode_change": [], "cmd_vel": []}
        self._thread = None
        self.is_running = False
        self.connection_status = "disconnected"
        self.last_connected_at = None
        self.reconnect_count = 0
        self.last_error = None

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
            self.connection_status = "unavailable"
            self.last_error = "websocket-client 미설치"
            logger.error("websocket-client 미설치 — 명령 수신 불가")
            return
        while self.is_running:
            ws = None
            try:
                self.connection_status = "connecting"
                self.reconnect_count += 1
                ws = websocket.create_connection(self._url, timeout=WS_TIMEOUT_SEC)
                self.connection_status = "connected"
                self.last_connected_at = time.time()
                self.last_error = None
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
                self.last_error = str(exc)
                self.connection_status = "reconnecting"
                logger.warning("command 링크 오류 (재접속 예정): %s", exc)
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
            linear_x = self._number(msg.get("linear_x", 0.0), "linear_x")
            angular_z = self._number(msg.get("angular_z", 0.0), "angular_z")
            if linear_x is None or angular_z is None:
                return
            self._notify("cmd_vel", linear_x, angular_z)
        elif msg_type == "mission_start":
            mission_type = msg.get("mission_type")
            if mission_type not in MISSION_TYPES:
                logger.warning("잘못된 mission_type=%r — 명령 무시", mission_type)
                return
            waypoints = self._waypoints(msg.get("waypoints", []))
            if waypoints is None:
                return
            self._notify("mission_start", mission_type, msg.get("mission_id"),
                         msg.get("map_id"), waypoints)
        elif msg_type == "mode_change":
            mode = msg.get("mode")
            if mode not in ROBOT_MODES:
                logger.warning("잘못된 mode=%r — 명령 무시", mode)
                return
            self._notify("mode_change", mode)
        else:
            logger.warning("미지원 명령 type=%r — 무시", msg_type)

    @staticmethod
    def _number(value, field_name):
        """유한한 숫자만 명령 값으로 허용한다."""
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            logger.warning("%s는 숫자여야 함: %r — 명령 무시", field_name, value)
            return None
        number = float(value)
        if not math.isfinite(number):
            logger.warning("%s는 유한한 숫자여야 함: %r — 명령 무시", field_name, value)
            return None
        return number

    @classmethod
    def _waypoints(cls, values):
        """웨이포인트를 (sequence_order, x, y) 튜플 목록으로 검증한다."""
        if not isinstance(values, list):
            logger.warning("waypoints는 배열이어야 함 — 명령 무시")
            return None
        waypoints = []
        for index, waypoint in enumerate(values):
            if not isinstance(waypoint, (list, tuple)) or len(waypoint) != 3:
                logger.warning("waypoints[%d] 형식 오류 — 명령 무시", index)
                return None
            sequence = cls._number(waypoint[0], f"waypoints[{index}].sequence_order")
            coord_x = cls._number(waypoint[1], f"waypoints[{index}].coord_x")
            coord_y = cls._number(waypoint[2], f"waypoints[{index}].coord_y")
            if sequence is None or coord_x is None or coord_y is None:
                return None
            waypoints.append((int(sequence), coord_x, coord_y))
        return waypoints

    def _notify(self, callback_type, *args):
        """콜백 하나의 오류가 WebSocket 수신 루프를 끊지 않게 한다."""
        for fn in self._callbacks[callback_type]:
            try:
                fn(*args)
            except Exception:
                logger.exception("%s 명령 콜백 처리 실패 — 연결은 유지", callback_type)

    def stop(self):
        self.is_running = False
        self.connection_status = "stopped"
        if self._thread is not None:
            self._thread.join(timeout=2.0)
