"""SLAM Toolbox 연동 — 지도 생성·저장·로드, 현재 포즈 (기획서 3.1·6.3).

포즈는 ros_runtime의 odom 구독을 우선 쓰고(SLAM 보정 포즈 토픽은 실기 구성에
따라 /pose 등으로 다름 — TODO 실기), 지도 저장은 slam_toolbox의 SaveMap 서비스
호출로 구현한다. rclpy가 없으면(개발 모드) 포즈 None·저장 실패를 돌려준다.

⚠실기 미검증 — Phase 2(SLAM 테스트 공간 맵핑)에서 토픽·서비스명을 실측으로
확정한다 (docs/TODO.md).
"""
import os

from src.utils.logger import get_logger

logger = get_logger("navigation")

SAVE_MAP_SERVICE = "/slam_toolbox/save_map"
SERVICE_WAIT_SEC = 3.0


class SlamInterface:
    """SLAM 연동 접점 — get_pose / save_map / load_map."""

    def __init__(self, config, ros_runtime):
        self._maps_dir = config["maps"]["save_dir"]
        self._ros = ros_runtime

    def get_pose(self):
        """현재 (x, y, yaw) — 아직 관측 없으면 None."""
        return self._ros.latest_odom()

    def save_map(self, map_id):
        """slam_toolbox SaveMap 서비스로 maps/{map_id}(.yaml + .pgm) 저장."""
        if not self._ros.is_available:
            logger.warning("save_map(%s) 무시 — 개발 모드(rclpy 없음)", map_id)
            return False
        try:
            from slam_toolbox.srv import SaveMap
            from std_msgs.msg import String
        except ImportError:
            logger.error("slam_toolbox 미설치 — save_map 불가 (apt: "
                         "ros-humble-slam-toolbox)")
            return False

        os.makedirs(self._maps_dir, exist_ok=True)
        client = self._ros.node.create_client(SaveMap, SAVE_MAP_SERVICE)
        if not client.wait_for_service(timeout_sec=SERVICE_WAIT_SEC):
            logger.error("SaveMap 서비스 없음(%s) — slam_toolbox 실행 확인",
                         SAVE_MAP_SERVICE)
            return False
        request = SaveMap.Request()
        name = String()
        name.data = os.path.join(self._maps_dir, str(map_id))
        request.name = name
        future = client.call_async(request)
        # 스핀은 ros_runtime 스레드가 돌리고 있다 — future 완료만 대기
        import time
        deadline = time.monotonic() + SERVICE_WAIT_SEC
        while not future.done() and time.monotonic() < deadline:
            time.sleep(0.05)
        ok = future.done() and future.result() is not None
        logger.info("지도 저장 %s: map_id=%s -> %s", "성공" if ok else "실패",
                    map_id, name.data)
        return ok

    def load_map(self, map_id):
        """저장된 지도 경로 반환 — Nav2 map_server 기동 인자로 쓴다.

        TODO(실기): localization 모드 전환(map_server load_map 서비스) 검증.
        """
        map_yaml = os.path.join(self._maps_dir, f"{map_id}.yaml")
        if not os.path.exists(map_yaml):
            logger.error("지도 없음: %s (scripts/record_map.py로 먼저 생성)", map_yaml)
            return None
        return map_yaml
