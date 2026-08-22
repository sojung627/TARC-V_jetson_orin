"""SLAM Toolbox 연동 — 지도 생성·저장·로드, 현재 포즈 (기획서 3.1·6.3).

포즈는 TF의 map→base_link 변환을 사용한다. Nav2 목표·웨이포인트·RETURN 좌표와
동일한 map frame만 노출하며, TF가 없을 때 odom 좌표로 조용히 대체하지 않는다.
지도 저장은 slam_toolbox의 SaveMap 서비스를 호출한다.

⚠실기 미검증 — Phase 2(SLAM 테스트 공간 맵핑)에서 토픽·서비스명을 실측으로
확정한다 (docs/TODO.md).
"""
import os

import yaml

from src.utils.logger import get_logger

logger = get_logger("navigation")

SAVE_MAP_SERVICE = "/slam_toolbox/save_map"
LOAD_MAP_SERVICE = "/map_server/load_map"
SERVICE_WAIT_SEC = 3.0


class SlamInterface:
    """SLAM 연동 접점 — get_pose / save_map / load_map."""

    def __init__(self, config, ros_runtime):
        self._maps_dir = config["maps"]["save_dir"]
        self._ros = ros_runtime

    def get_pose(self):
        """map frame 현재 (x, y, yaw) — TF가 없으면 None."""
        return self._ros.latest_map_pose()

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
        try:
            ok = future.done() and future.result() is not None
        except Exception as exc:
            logger.error("지도 저장 서비스 오류: %s", exc)
            ok = False
        logger.info("지도 저장 %s: map_id=%s -> %s", "성공" if ok else "실패",
                    map_id, name.data)
        return ok

    def load_map(self, map_id):
        """지도 파일을 검증하고 Nav2 map_server에 로드한다.

        map_server와 localization 스택(AMCL 등)은 먼저 기동되어 있어야 한다.
        서비스가 없거나 지도 검증에 실패하면 None을 반환한다.
        """
        map_yaml = os.path.join(self._maps_dir, f"{map_id}.yaml")
        if not os.path.exists(map_yaml):
            logger.error("지도 YAML 없음: %s", map_yaml)
            return None

        try:
            with open(map_yaml, encoding="utf-8") as stream:
                map_config = yaml.safe_load(stream)
            required_keys = {
                "image", "resolution", "origin", "negate",
                "occupied_thresh", "free_thresh",
            }
            missing_keys = required_keys - set(map_config or {})
            if missing_keys:
                logger.error("지도 YAML 필수 항목 누락: %s (%s)",
                             map_yaml, ", ".join(sorted(missing_keys)))
                return None

            image_path = map_config["image"]
            if not isinstance(image_path, str) or not image_path:
                logger.error("지도 YAML image 항목이 올바르지 않음: %s", map_yaml)
                return None
            if not os.path.isabs(image_path):
                image_path = os.path.join(os.path.dirname(map_yaml), image_path)
            if not os.path.exists(image_path):
                logger.error("지도 이미지 없음: %s", image_path)
                return None
            if not image_path.lower().endswith(".pgm"):
                logger.error("지도 이미지는 .pgm 파일이어야 함: %s", image_path)
                return None
        except (OSError, yaml.YAMLError, TypeError, ValueError) as exc:
            logger.error("지도 YAML 읽기 실패: %s (%s)", map_yaml, exc)
            return None

        if not self._ros.is_available:
            logger.warning("지도 검증 완료, map_server 로드 생략 — ROS 사용 불가: %s",
                           map_yaml)
            return map_yaml

        try:
            from nav2_msgs.srv import LoadMap
        except ImportError:
            logger.error("nav2_msgs 미설치 — map_server 지도 로드 불가")
            return None

        client = self._ros.node.create_client(LoadMap, LOAD_MAP_SERVICE)
        if not client.wait_for_service(timeout_sec=SERVICE_WAIT_SEC):
            logger.error("map_server 서비스 없음: %s — localization 스택 기동 확인",
                         LOAD_MAP_SERVICE)
            return None

        request = LoadMap.Request()
        request.map_url = os.path.abspath(map_yaml)
        future = client.call_async(request)
        import time
        deadline = time.monotonic() + SERVICE_WAIT_SEC
        while not future.done() and time.monotonic() < deadline:
            time.sleep(0.05)
        try:
            response = future.result() if future.done() else None
        except Exception as exc:
            logger.error("map_server 지도 로드 서비스 오류: %s", exc)
            return None
        if response is None:
            logger.error("map_server 지도 로드 응답 없음: %s", map_yaml)
            return None
        if getattr(response, "result", None) != LoadMap.Response.RESULT_SUCCESS:
            logger.error("map_server 지도 로드 실패(result=%s): %s",
                         getattr(response, "result", None), map_yaml)
            return None
        logger.info("map_server 지도 로드 성공: %s", map_yaml)
        return map_yaml
