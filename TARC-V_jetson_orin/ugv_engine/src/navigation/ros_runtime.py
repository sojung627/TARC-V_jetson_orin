"""ROS 2 런타임 접점 — rclpy 초기화·노드·스핀 스레드를 한 곳에 모은다.

기획서 3.1 폴더 구조에는 없는 신규 파일(🔷 구현 편의): slam/nav/teleop이
각자 rclpy를 초기화하면 노드·스핀이 세 벌 생긴다 — 접점을 하나로 모으고,
rclpy가 없으면(개발 PC) is_available=False로 조용히 내려앉아 나머지 엔진
(카메라·통신·상태기)이 단위 개발을 계속할 수 있게 한다 (기획서 3장 원칙 ④).
실기에서는 ROS 2 Humble 설치 전제(기획서 5.1) — 없으면 경고 로그가 남는다.
"""
import threading

from src.utils.logger import get_logger

logger = get_logger("navigation")


class RosRuntime:
    """rclpy 수명주기 + 공용 퍼블리셔(cmd_vel)·구독(odom) 보유."""

    def __init__(self, node_name="ugv_engine"):
        self.is_available = False
        self._node = None
        self._executor_thread = None
        self._cmd_vel_pub = None
        self._latest_odom = None      # (x, y, yaw) — odom 콜백이 갱신
        self._latest_battery_pct = None
        self._battery_lock = threading.Lock()
        self._odom_lock = threading.Lock()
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

        rclpy.init()
        self._node = rclpy.create_node(self._node_name)
        self._cmd_vel_pub = self._node.create_publisher(Twist, "cmd_vel", 10)
        self._node.create_subscription(Odometry, "odom", self._on_odom, 10)
        self._node.create_subscription(BatteryState, "battery_state", self._on_battery_state, 10)
        self._executor_thread = threading.Thread(
            target=rclpy.spin, args=(self._node,), daemon=True)
        self._executor_thread.start()
        logger.info("ROS 2 노드 기동: %s (cmd_vel 퍼블리셔·odom 구독)", self._node_name)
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

    # 추가 - 터틀봇 토픽명 다르면 에러 뜸 수정 필요
    def _on_battery_state(self, msg):
        """ROS BatteryState의 percentage를 0~100 값으로 보관한다."""

        percentage = float(msg.percentage)

        # sensor_msgs/BatteryState.percentage는 일반적으로 0.0~1.0 범위다.
        if percentage < 0.0:
            return

        battery_pct = max(0.0, min(100.0, percentage * 100.0))

        with self._battery_lock:
            self._latest_battery_pct = battery_pct


    # 추가 - 터틀봇 토픽명 다르면 에러 뜸 수정 필요
    def latest_battery_pct(self):
        """최신 배터리 잔량(0~100). 아직 수신하지 못했으면 None."""

        with self._battery_lock:
            return self._latest_battery_pct
            

    def latest_odom(self):
        """최신 (x, y, yaw) — 아직 odom이 없으면 None."""
        with self._odom_lock:
            return self._latest_odom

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
