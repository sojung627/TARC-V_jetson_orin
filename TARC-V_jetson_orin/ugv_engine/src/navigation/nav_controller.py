"""Nav2 연동 — 웨이포인트 순찰 주행·복귀 주행 (기획서 3.1·4.2·6.3).

NavigateToPose 액션 클라이언트로 웨이포인트를 하나씩 주행한다. 도달 시
on_waypoint_reached(seq) 콜백 후 다음 웨이포인트로 — 마지막이면 처음부터 반복
(config nav.patrol_loop, 기획서 4.2 순찰 루프). rclpy가 없으면(개발 모드)
주행 요청을 로그만 남기고 무시한다.

⚠실기 미검증 — Phase 2(웨이포인트 순찰 알고리즘)에서 검증한다 (docs/TODO.md).
"""
import math
import threading

from src.utils.logger import get_logger

logger = get_logger("navigation")


class NavController:
    """Nav2 액션 클라이언트 — start_patrol / go_to / pause / resume / cancel."""

    def __init__(self, config, ros_runtime):
        self._nav_cfg = config["nav"]
        self._map_frame = self._nav_cfg.get("map_frame", "map")
        self._max_retries = self._nav_cfg.get("max_retries", 2)
        self._ros = ros_runtime
        self._action_client = None
        self._goal_handle = None
        self._waypoints = []        # [(seq, x, y)] — sequence_order 정렬 전제
        self._current_index = 0
        self._retry_count = 0
        self._is_patrolling = False
        self._is_paused = False
        self._lock = threading.Lock()
        self.on_waypoint_reached = None   # fn(seq) — realtime_loop가 건다
        self.on_navigation_failed = None  # fn(label) — 반복 실패 시 ERROR 전환

    # ---------- 내부: 액션 클라이언트 ----------

    def _ensure_client(self):
        if not self._ros.is_available:
            return False
        try:
            if self._action_client is None:
                from nav2_msgs.action import NavigateToPose
                from rclpy.action import ActionClient
                self._action_client = ActionClient(
                    self._ros.node, NavigateToPose, "navigate_to_pose")
            return self._action_client.wait_for_server(timeout_sec=3.0)
        except Exception:
            logger.exception("Nav2 action client 준비 실패")
            return False

    def _send_goal(self, x_m, y_m, on_result):
        """NavigateToPose goal 전송 — 결과 콜백으로 잇는다."""
        from geometry_msgs.msg import PoseStamped
        from nav2_msgs.action import NavigateToPose

        goal = NavigateToPose.Goal()
        pose = PoseStamped()
        pose.header.frame_id = self._map_frame
        pose.pose.position.x = float(x_m)
        pose.pose.position.y = float(y_m)
        pose.pose.orientation.w = 1.0   # 방향 무지정 — 도달만 판정
        goal.pose = pose

        send_future = self._action_client.send_goal_async(goal)

        def _on_accepted(future):
            try:
                handle = future.result()
            except Exception:
                logger.exception("Nav2 goal 전송 실패 (%.2f, %.2f)", x_m, y_m)
                on_result(None)
                return
            if handle is None or not handle.accepted:
                logger.error("Nav2 goal 거부 (%.2f, %.2f)", x_m, y_m)
                on_result(None)
                return
            with self._lock:
                self._goal_handle = handle
            handle.get_result_async().add_done_callback(on_result)

        send_future.add_done_callback(_on_accepted)

    # ---------- 순찰 (기획서 4.2) ----------

    def start_patrol(self, waypoints):
        """웨이포인트 순찰 시작 — waypoints: [(sequence_order, x, y)] 정렬 리스트."""
        if not waypoints:
            logger.error("웨이포인트가 비어 있다 — 순찰 시작 불가")
            return False
        if not self._ensure_client():
            logger.warning("Nav2 서버 없음 — 순찰 요청 무시 (개발 모드/Nav2 미기동)")
            return False
        with self._lock:
            self._waypoints = sorted(waypoints, key=lambda w: w[0])
            self._current_index = 0
            self._retry_count = 0
            self._is_patrolling = True
            self._is_paused = False
        try:
            self._drive_to_current()
        except Exception:
            with self._lock:
                self._is_patrolling = False
            logger.exception("첫 Nav2 goal 전송 실패 — 순찰 시작 취소")
            return False
        logger.info("순찰 시작 — 웨이포인트 %d개, 반복=%s",
                    len(waypoints), self._nav_cfg.get("patrol_loop", True))
        return True

    def _drive_to_current(self):
        with self._lock:
            if not self._is_patrolling or self._is_paused:
                return
            seq, x_m, y_m = self._waypoints[self._current_index]
        logger.info("웨이포인트 #%s 주행 (%.2f, %.2f)", seq, x_m, y_m)
        self._send_goal(x_m, y_m, self._on_patrol_goal_done)

    def _on_patrol_goal_done(self, future):
        """Nav2 결과 확인 후 다음 웨이포인트 또는 재시도 (기획서 4.2)."""
        if future is None:
            succeeded = False
            canceled = False
        else:
            try:
                result = future.result()
            except Exception:
                logger.exception("Nav2 순찰 결과 수신 실패")
                result = None
            status = getattr(result, "status", None)
            succeeded = status == 4       # GoalStatus.STATUS_SUCCEEDED
            canceled = status == 5       # GoalStatus.STATUS_CANCELED

        with self._lock:
            if not self._is_patrolling:
                return
            seq = self._waypoints[self._current_index][0]

        if canceled:
            logger.warning("웨이포인트 #%s 주행 취소", seq)
            return

        if not succeeded:
            with self._lock:
                self._retry_count += 1
                retry_count = self._retry_count
            if retry_count <= self._max_retries:
                logger.warning("웨이포인트 #%s 주행 실패 — 재시도 %d/%d",
                               seq, retry_count, self._max_retries)
                self._drive_to_current()
                return

            logger.error("웨이포인트 #%s 주행 반복 실패 — 순찰 중지", seq)
            self.cancel()
            if self.on_navigation_failed:
                self.on_navigation_failed(f"웨이포인트 #{seq} 주행 실패")
            return

        with self._lock:
            self._retry_count = 0
        if self.on_waypoint_reached:
            self.on_waypoint_reached(seq)
        with self._lock:
            self._current_index += 1
            if self._current_index >= len(self._waypoints):
                if not self._nav_cfg.get("patrol_loop", True):
                    self._is_patrolling = False
                    logger.info("순찰 완료 (반복 없음)")
                    return
                self._current_index = 0   # 첫 웨이포인트부터 반복
        self._drive_to_current()

    # ---------- 단발 주행·복귀 (기획서 4.5) ----------

    def go_to(self, x_m, y_m, label="복귀"):
        """단일 지점 주행 — RETURN(복귀 지점/마지막 연결 지점) 공용."""
        if not self._ensure_client():
            logger.warning("Nav2 서버 없음 — go_to(%s) 무시", label)
            return False
        self.cancel()   # 진행 중 goal 정리 후 단발 주행
        logger.info("%s 주행 시작 (%.2f, %.2f)", label, x_m, y_m)
        def _on_return_done(future):
            if future is None:
                succeeded = False
                canceled = False
            else:
                try:
                    result = future.result()
                except Exception:
                    logger.exception("Nav2 복귀 결과 수신 실패")
                    result = None
                status = getattr(result, "status", None)
                succeeded = status == 4
                canceled = status == 5

            if succeeded:
                logger.info("%s 주행 성공", label)
            elif canceled:
                logger.warning("%s 주행 취소", label)
            else:
                logger.error("%s 주행 실패", label)
                if self.on_navigation_failed:
                    self.on_navigation_failed(f"{label} 실패")

        self._send_goal(x_m, y_m, _on_return_done)
        return True

    # ---------- 제어 ----------

    def pause(self):
        with self._lock:
            self._is_paused = True
        self._cancel_active_goal()

    def resume(self):
        with self._lock:
            self._is_paused = False
        self._drive_to_current()

    def cancel(self):
        """순찰 중단 + 진행 중 goal 취소 — 모드 이탈 시 상태기가 부른다."""
        with self._lock:
            self._is_patrolling = False
        self._cancel_active_goal()

    def _cancel_active_goal(self):
        with self._lock:
            handle = self._goal_handle
            self._goal_handle = None
        if handle is not None:
            try:
                handle.cancel_goal_async()
            except Exception:
                logger.exception("goal 취소 실패")

    @staticmethod
    def distance_m(pose_a, pose_b):
        """(x, y[, yaw]) 두 점 사이 평면 거리 — 도달 판정 보조."""
        return math.hypot(pose_a[0] - pose_b[0], pose_a[1] - pose_b[1])
