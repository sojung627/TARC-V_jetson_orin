"""실시간 루프 조립 — 전 모듈을 스레드로 엮는 감독자 (기획서 3.1·3.2, kiosk 구조 이식).

run_pipeline(config) 한 번으로:
  ROS 런타임 → 카메라 → 배터리·페일세이프 → 상태기 → 항법·조종 → 통신(4채널)
을 조립·기동하고 PipelineState를 돌려준다. 감독 루프(10Hz)가 페일세이프 판정·
데드맨·RETURN 도달 판정을 잇는다.

모드별 채널 정책 (기획서 3.2 + 2026-08-18 앱 연동 결정):
  PATROL → 프레임 채널 ON · WebRTC ON(comms.patrol_video_enabled — 앱 상시 참관,
           끄면 기획서 원안대로 OFF) · teleop OFF · (온보드 추론 ON — 켠 경우)
  CQB    → 프레임 채널 ON(관제 PERSON 추론) · WebRTC ON · teleop ON
  RETURN/IDLE/ERROR → 채널 전부 OFF, 주행 취소
"""
import datetime
import threading
import time

from src.capture.camera_stream import CameraStream
from src.comms.command_receiver import CommandReceiver
from src.comms.frame_sender import FrameSender
from src.comms.telemetry_sender import TelemetrySender
from src.comms.video_streamer import VideoStreamer
from src.inference.alert_filter import AlertFilter
from src.mission.mission_manager import MissionManager, MissionType, RobotStatus
from src.navigation.nav_controller import NavController
from src.navigation.ros_runtime import RosRuntime
from src.navigation.slam_interface import SlamInterface
from src.navigation.teleop_controller import TeleopController
from src.safety.battery_reader import create_battery_reader
from src.safety.failsafe import FailsafeAction, FailsafeMonitor
from src.utils.logger import get_logger

logger = get_logger("pipeline")

SUPERVISOR_HZ = 10
CAMERA_OPEN_RETRY_SEC = 3.0


def _connection_snapshot(module):
    """모듈 연결 상태를 telemetry에 실을 수 있는 dict로 변환한다."""
    if module is None:
        return {
            "status": "not_started",
            "last_connected_at": None,
            "reconnect_count": 0,
            "last_error": None,
        }
    return {
        "status": getattr(module, "connection_status", "unknown"),
        "last_connected_at": getattr(module, "last_connected_at", None),
        "reconnect_count": getattr(module, "reconnect_count", 0),
        "last_error": getattr(module, "last_error", None),
    }


class PipelineState:
    """조립 결과 보유 + 외부 접점 (main.py의 창 루프·종료가 쓴다)."""

    def __init__(self):
        self.is_running = True
        self.camera = None
        self.mission = None
        self.last_link_pose = None   # 마지막 연결 지점 — 두절 복귀 목표 (기획서 4.5)
        self._modules = []           # stop() 호출 순서대로

    def get_frame(self):
        """최신 카메라 프레임(BGR) — 없으면 None (미리보기·송신 공용)."""
        if self.camera is None or not self.camera.is_running:
            return None
        try:
            return self.camera.capture_frame()
        except RuntimeError:
            return None

    def register(self, module):
        self._modules.append(module)
        return module

    def shutdown(self):
        self.is_running = False
        for module in reversed(self._modules):
            try:
                stop = getattr(module, "stop", None) or getattr(module, "shutdown", None)
                if stop:
                    stop()
            except Exception:
                logger.exception("모듈 종료 실패: %r", module)


def _start_camera_with_retry(config, state):
    """카메라 기동 — 첫 오픈 실패 시 자동 재연결 반복 (기획서 4.1)."""
    def _try_start():
        while state.is_running:
            camera = CameraStream(config)
            state.camera = camera
            try:
                camera.start()
                state.register(camera)
                return
            except RuntimeError as exc:
                camera.connection_status = "error"
                camera.last_error = str(exc)
                logger.warning("카메라 오픈 실패 — %.0f초 후 재시도: %s",
                               CAMERA_OPEN_RETRY_SEC, exc)
                time.sleep(CAMERA_OPEN_RETRY_SEC)
    threading.Thread(target=_try_start, daemon=True).start()


class OnboardVisionWorker:
    """온보드 추론 스레드 — PATROL 중 infer_fps로 탐지→경보 승격→telemetry 송신.

    경보에는 스냅샷 JPEG(base64)를 동반한다 — "모든 Alert는 image_url 동반"
    원칙(기획서 7.1)을 온보드 경로에서도 지키기 위해 c2_server가 수신 시 파일로
    저장해 image_url을 만든다 (🔷 이 문서 정의 경로).
    """

    def __init__(self, config, state, telemetry):
        vision_cfg = config["vision"]
        self._jpeg_quality = config["comms"]["jpeg_quality"]
        self._interval_sec = 1.0 / vision_cfg.get("infer_fps", 2)
        self._robot_id = config["robot"]["robot_id"]
        self._state = state
        self._telemetry = telemetry
        self._filter = AlertFilter(vision_cfg["conf_threshold"],
                                   vision_cfg["alert_cooldown_sec"])
        self._detector = None
        self._thread = None
        self.is_active = False

    def start(self, detector):
        self._detector = detector
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def _run(self):
        import base64
        import cv2
        while self._state.is_running:
            if not self.is_active:
                time.sleep(0.2)
                continue
            started = time.monotonic()
            frame = self._state.get_frame()
            if frame is not None:
                detections = self._detector.detect(frame)
                for alert in self._filter.update(detections, time.monotonic()):
                    ok, jpeg = cv2.imencode(".jpg", frame,
                                            [cv2.IMWRITE_JPEG_QUALITY,
                                             self._jpeg_quality])
                    self._telemetry.send_alert({
                        "robot_id": self._robot_id,
                        "threat_type": alert["label"],
                        "conf": alert["conf"],
                        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        "snapshot_b64": (base64.b64encode(jpeg.tobytes()).decode()
                                         if ok else None),
                    })
                    logger.warning("온보드 경보 승격: %s (conf=%.2f)",
                                   alert["label"], alert["conf"])
            elapsed = time.monotonic() - started
            time.sleep(max(0.0, self._interval_sec - elapsed))

    def stop(self):
        self.is_active = False


def run_pipeline(config):
    """전 모듈 조립·기동 — PipelineState 반환 (기획서 6.3)."""
    state = PipelineState()
    nav_cfg = config["nav"]
    robot_id = config["robot"]["robot_id"]

    # --- 계층 조립 (기획서 4.1 기동 순서) ---
    ros = state.register(RosRuntime(nav_cfg).start())
    _start_camera_with_retry(config, state)
    battery = create_battery_reader(config, ros)
    failsafe = FailsafeMonitor(config)
    mission = MissionManager()
    state.mission = mission
    slam = SlamInterface(config, ros)
    nav = NavController(config, ros)
    teleop = TeleopController(config, ros.publish_cmd_vel)
    telemetry = None
    frame_sender = None
    video = None
    command = None

    def _on_navigation_failed(reason):
        logger.error("항법 실패 — ERROR 전환: %s", reason)
        mission.request_mode(RobotStatus.ERROR)

    nav.on_navigation_failed = _on_navigation_failed

    def _state_snapshot():
        pose = slam.get_pose() or (None, None, None)
        battery_pct = battery.read_pct()   # ros 소스는 첫 수신 전 None (DB 컬럼 nullable)
        return {
            "robot_id": robot_id,
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "x": pose[0], "y": pose[1], "yaw": pose[2],
            "status": mission.current_status,
            "battery_level": None if battery_pct is None else round(battery_pct),
            "connection": {
                "camera": _connection_snapshot(state.camera),
                "c2_telemetry": _connection_snapshot(telemetry),
                "c2_command": _connection_snapshot(command),
                "vision_frames": _connection_snapshot(frame_sender),
                "webrtc": _connection_snapshot(video),
            },
        }

    telemetry = state.register(TelemetrySender(config, _state_snapshot).start())
    frame_sender = state.register(FrameSender(config, state.get_frame).start())
    video = state.register(VideoStreamer(config, state.get_frame))
    command = state.register(CommandReceiver(config))

    # --- 온보드 추론 (선택 — config_onboard.yaml 프리셋) ---
    onboard = None
    if config["vision"].get("onboard_enabled", False):
        from src.inference.onboard_detector import OnboardDetector
        detector = OnboardDetector(config)
        if detector.load():
            onboard = state.register(
                OnboardVisionWorker(config, state, telemetry).start(detector))

    # --- 모드 전환 시 채널 정책 (기획서 3.2) ---
    pending = {"waypoints": [], "map_id": None}

    def _all_channels_off():
        frame_sender.set_active(False)
        video.stop_stream()
        teleop.is_active = False
        if onboard:
            onboard.is_active = False

    def _enter_patrol(prev):
        teleop.is_active = False
        frame_sender.set_active(True)
        if onboard:
            onboard.is_active = True
        if config["comms"].get("patrol_video_enabled", False):
            video.start_stream()   # 앱 상시 참관 (2026-08-18 결정 — 모듈 독스트링)
        else:
            video.stop_stream()

    def _enter_cqb(prev):
        nav.cancel()
        # 기본판은 vision_server가 탐지하므로 CQB에서도 이 저FPS 채널이 필요하다.
        # WebRTC는 통제관 시청용이며 추론 입력을 대체하지 않는다.
        frame_sender.set_active(True)
        if onboard:
            onboard.is_active = False
        teleop.is_active = True
        video.start_stream()   # 실시간 SLAM은 slam_toolbox가 상시 — 기획서 4.3

    def _enter_return(prev):
        _all_channels_off()
        nav.cancel()
        teleop.stop()
        if failsafe.last_reason == "link_lost" and state.last_link_pose is not None:
            x_m, y_m = state.last_link_pose[0], state.last_link_pose[1]
            nav.go_to(x_m, y_m, label="마지막 연결 지점 복귀")   # 기획서 4.5
        else:
            nav.go_to(nav_cfg["home_x_m"], nav_cfg["home_y_m"], label="복귀 지점 복귀")

    def _enter_idle(prev):
        _all_channels_off()
        nav.cancel()
        teleop.stop()
        if prev == RobotStatus.CQB:
            map_id = pending["map_id"] or f"cqb_{int(time.time())}"
            slam.save_map(map_id)   # CQB 종료 시 맵 저장 (기획서 4.3)

    def _enter_error(prev):
        _all_channels_off()
        nav.cancel()
        teleop.stop()
        ros.publish_cmd_vel(0.0, 0.0)

    mission.add_on_enter(RobotStatus.PATROL, _enter_patrol)
    mission.add_on_enter(RobotStatus.CQB, _enter_cqb)
    mission.add_on_enter(RobotStatus.RETURN, _enter_return)
    mission.add_on_enter(RobotStatus.IDLE, _enter_idle)
    mission.add_on_enter(RobotStatus.ERROR, _enter_error)

    # --- C2 명령 → 상태기 (기획서 8.2) ---
    def _on_mission_start(mission_type, mission_id, map_id, waypoints):
        target = (RobotStatus.PATROL if mission_type == MissionType.PATROL
                  else RobotStatus.CQB)
        if not mission.can_transition(target):
            logger.error("임무 시작 거부 — 허용되지 않은 상태 전이: %s -> %s",
                         mission.current_status, target)
            return {
                "ok": False,
                "error": f"상태 전이 불가: {mission.current_status} -> {target}",
                "status": mission.current_status,
            }
        # 빈 경로 PATROL 거부 — c2_server 가드의 2차 방어 (2026-08-18).
        # 통과시키면 상태만 PATROL인 채 제자리에 머무는 반쪽 임무가 된다
        if mission_type == MissionType.PATROL and not waypoints:
            logger.error("PATROL 시작 거부 — 웨이포인트 없음 (map_id=%s). "
                         "C2에서 경로 저장(POST /api/waypoints) 후 재시도", map_id)
            return {"ok": False, "error": "웨이포인트 없음", "status": mission.current_status}
        if mission_type == MissionType.PATROL:
            if slam.load_map(map_id) is None:
                logger.error("PATROL 시작 거부 — 지도 로드 실패 (map_id=%s)", map_id)
                return {
                    "ok": False,
                    "error": f"지도 로드 실패: {map_id}",
                    "status": mission.current_status,
                }
            if not nav.start_patrol(waypoints):
                logger.error("PATROL 시작 거부 — Nav2 서버/goal action 사용 불가")
                return {
                    "ok": False,
                    "error": "Nav2 시작 실패 — navigation stack 상태 확인",
                    "status": mission.current_status,
                }
        pending["waypoints"] = waypoints
        pending["map_id"] = map_id
        if not mission.request_mode(target):
            if mission_type == MissionType.PATROL:
                nav.cancel()
            logger.error("임무 시작 거부 — 상태 전이 실패: %s -> %s",
                         mission.current_status, target)
            return {
                "ok": False,
                "error": f"상태 전이 실패: {mission.current_status} -> {target}",
                "status": mission.current_status,
            }
        mission.mission_id = mission_id
        return {"ok": True, "error": None, "status": mission.current_status}

    command.on_mission_start(_on_mission_start)
    command.on_mode_change(lambda mode: mission.request_mode(mode))
    command.on_cmd_vel(teleop.apply_cmd_vel)
    command.start()

    # --- 감독 루프 (10Hz) — 페일세이프·데드맨·RETURN 도달 판정 ---
    def _supervisor():
        reach_radius_m = nav_cfg["waypoint_reach_radius_m"]
        while state.is_running:
            link_ok = telemetry.is_link_ok
            pose = slam.get_pose()
            if link_ok and pose is not None:
                state.last_link_pose = pose

            action = failsafe.update(link_ok, battery.read_pct())
            status = mission.current_status
            if action == FailsafeAction.STOP and status != RobotStatus.ERROR:
                logger.error("페일세이프 STOP (%s) — 그 자리 정지·경보 (기획서 4.5)",
                             failsafe.last_reason)
                mission.request_mode(RobotStatus.ERROR)
            elif action == FailsafeAction.RETURN and status in (
                    RobotStatus.PATROL, RobotStatus.CQB):
                logger.warning("페일세이프 RETURN (%s) — 복귀 전환", failsafe.last_reason)
                ros.publish_cmd_vel(0.0, 0.0)   # 즉시 정지 후 복귀 (기획서 4.5)
                mission.request_mode(RobotStatus.RETURN)

            teleop.check_deadman()

            # RETURN 도달 판정 → IDLE 복귀 (기획서 4.4)
            if mission.current_status == RobotStatus.RETURN and pose is not None:
                target = (state.last_link_pose
                          if failsafe.last_reason == "link_lost"
                          and state.last_link_pose is not None
                          else (nav_cfg["home_x_m"], nav_cfg["home_y_m"]))
                if NavController.distance_m(pose, target) <= reach_radius_m:
                    logger.info("복귀 완료 — IDLE 전환")
                    mission.request_mode(RobotStatus.IDLE)

            time.sleep(1.0 / SUPERVISOR_HZ)

    threading.Thread(target=_supervisor, daemon=True).start()
    logger.info("파이프라인 조립 완료 — 상태 %s", mission.current_status)
    return state
