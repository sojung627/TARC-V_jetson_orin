"""ROS 2 런타임 접점 — rclpy 초기화·노드·스핀 스레드를 한 곳에 모은다.

기획서 3.1 폴더 구조에는 없는 신규 파일(🔷 구현 편의): slam/nav/teleop이
각자 rclpy를 초기화하면 노드·스핀이 세 벌 생긴다 — 접점을 하나로 모으고,
rclpy가 없으면(개발 PC) is_available=False로 조용히 내려앉아 나머지 엔진
(카메라·통신·상태기)이 단위 개발을 계속할 수 있게 한다 (기획서 3장 원칙 ④).
실기에서는 ROS 2 Humble 설치 전제(기획서 5.1) — 없으면 경고 로그가 남는다.
"""
import math
import threading
import time

from src.utils.logger import get_logger

logger = get_logger("navigation")


class RosRuntime:
    """rclpy 수명주기 + 공용 퍼블리셔(cmd_vel)·구독(odom·battery_state) 보유."""

    def __init__(self, nav_config=None, node_name="ugv_engine"):
        nav_config = nav_config or {}
        self._map_frame = nav_config.get("map_frame", "map")
        self._base_frame = nav_config.get("base_frame", "base_link")
        self.is_available = False
        self._node = None
        self._executor_thread = None
        self._cmd_vel_pub = None
        self._latest_odom = None      # (x, y, yaw) — odom 콜백이 갱신
        self._latest_battery = None   # (percentage, voltage_v) — OpenCR가 발행
        self._odom_lock = threading.Lock()
        self._battery_lock = threading.Lock()
        self._tf_buffer = None
        self._tf_listener = None
        self._last_tf_warning_at = 0.0
        try:
            import rclpy  # noqa: F401
            self._node_name = node_name
        except ImportError:
            logger.warning("rclpy 없음 — 항법·구동 없이 개발 모드로 동작 "
                           "(실기는 source /opt/ros/humble/setup.bash 후 실행)")
            return
        self.is_available = True

    def start(self):
        """rclpy 초기화 + 노드 생성 + 스핀 스레드 기동. 개발 모드면 no-op."""
        if not self.is_available:
            return self
        import rclpy
        from geometry_msgs.msg import Twist
        from nav_msgs.msg import Odometry
        from sensor_msgs.msg import BatteryState
        from tf2_ros import Buffer, TransformListener

        rclpy.init()
        self._node = rclpy.create_node(self._node_name)
        self._cmd_vel_pub = self._node.create_publisher(Twist, "cmd_vel", 10)
        self._node.create_subscription(Odometry, "odom", self._on_odom, 10)
        # battery_state: TurtleBot3 OpenCR가 발행 (2026-08-18 플랫폼 확정 — 기획서 0.2)
        self._node.create_subscription(BatteryState, "battery_state",
                                       self._on_battery, 10)
        self._tf_buffer = Buffer()
        self._tf_listener = TransformListener(self._tf_buffer, self._node)
        self._executor_thread = threading.Thread(
            target=rclpy.spin, args=(self._node,), daemon=True)
        self._executor_thread.start()
        logger.info("ROS 2 노드 기동: %s (cmd_vel 퍼블리셔·odom/battery_state 구독)",
                    self._node_name)
        return self

    @property
    def node(self):
        return self._node

    def _on_odom(self, msg):
        """odom 구독 콜백 — 쿼터니언 → yaw 평면 변환 후 최신값 보관."""
        import math
        q = msg.pose.pose.orientation
        yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y),
                         1.0 - 2.0 * (q.y * q.y + q.z * q.z))
        with self._odom_lock:
            self._latest_odom = (msg.pose.pose.position.x,
                                 msg.pose.pose.position.y, yaw)

    def latest_odom(self):
        """최신 (x, y, yaw) — 아직 odom이 없으면 None."""
        with self._odom_lock:
            return self._latest_odom

    def latest_map_pose(self):
        """TF의 map→base_link 기준 최신 (x, y, yaw). TF가 없으면 None."""
        if not self.is_available or self._tf_buffer is None:
            return None
        try:
            from rclpy.time import Time
            transform = self._tf_buffer.lookup_transform(
                self._map_frame, self._base_frame, Time())
        except Exception as exc:
            now = time.monotonic()
            if now - self._last_tf_warning_at >= 5.0:
                logger.warning(
                    "TF 조회 실패 %s -> %s — 위치/RETURN 판정 보류: %s",
                    self._map_frame, self._base_frame, exc,
                )
                self._last_tf_warning_at = now
            return None
        translation = transform.transform.translation
        q = transform.transform.rotation
        yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y),
                         1.0 - 2.0 * (q.y * q.y + q.z * q.z))
        return (translation.x, translation.y, yaw)

    def _on_battery(self, msg):
        """battery_state 구독 콜백 — 해석(%·전압 환산)은 battery_reader 몫."""
        with self._battery_lock:
            self._latest_battery = (msg.percentage, msg.voltage)

    def latest_battery(self):
        """최신 (percentage, voltage_v) — 아직 수신 없으면 None."""
        with self._battery_lock:
            return self._latest_battery

    def publish_cmd_vel(self, linear_x_mps, angular_z_rps):
        """cmd_vel 발행 — teleop·정지 명령 공용 접점. 개발 모드면 no-op."""
        if not self.is_available or self._cmd_vel_pub is None:
            return
        from geometry_msgs.msg import Twist
        msg = Twist()
        msg.linear.x = float(linear_x_mps)
        msg.angular.z = float(angular_z_rps)
        self._cmd_vel_pub.publish(msg)

    def shutdown(self):
        if not self.is_available or self._node is None:
            return
        import rclpy
        self._node.destroy_node()
        rclpy.shutdown()
