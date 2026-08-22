"""실행 환경 기록 — 이 실행이 어떤 하드웨어에서 돌았는지 시작 로그에 남긴다.

gesture_kiosk env_report 이식. config runtime 절의 타깃 명세(선언값)와 실제
감지값(실측)을 나란히 남긴다 — 둘이 어긋나면 기기 오설치다 (RPi4판 config를
Jetson에 얹는 류의 사고를 시작 로그에서 바로 잡는다). 카메라 협상 결과는
카메라를 여는 쪽(camera_stream)이 기록한다.
"""
import os
import platform

from src.utils.logger import get_logger

logger = get_logger("utils")


def _physical_memory_gb():
    """장착 RAM(GB). 실패 시 None (기록용 — 판정에는 안 쓴다)."""
    try:
        if hasattr(os, "sysconf") and "SC_PHYS_PAGES" in os.sysconf_names:
            total_bytes = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
            return round(total_bytes / 1024 ** 3, 1)
    except Exception:
        pass
    return None


def _ros_status():
    """ROS 2 런타임 가용성 — 배포 전제(기획서 5.1) 확인의 첫 단추."""
    distro = os.environ.get("ROS_DISTRO", "미설정")
    try:
        import rclpy  # noqa: F401 — 존재 확인만
        rclpy_state = "가용"
    except ImportError:
        rclpy_state = "불가 — 개발 모드(항법·구동 꺼짐)"
    return distro, rclpy_state


def collect_environment(config):
    """실제 실행 환경 스냅샷 dict — 로깅과 분리해 단위 테스트 가능하게 한다."""
    distro, rclpy_state = _ros_status()
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": platform.python_version(),
        "cpu": platform.processor() or platform.machine(),
        "cpu_cores": os.cpu_count(),
        "ram_gb": _physical_memory_gb(),
        "ros_distro": distro,
        "rclpy": rclpy_state,
        "declared_target": config.get("runtime") or {},   # config runtime 절 — 타깃 명세
    }


def log_environment(config):
    """실행 환경(실측)과 타깃 하드웨어 명세(config 선언)를 시작 로그로 남긴다."""
    env = collect_environment(config)
    logger.info(
        "실행 환경(실측): OS=%s · Python=%s · CPU=%s(%s코어) · RAM=%sGB",
        env["os"], env["python"], env["cpu"], env["cpu_cores"],
        "확인불가" if env["ram_gb"] is None else env["ram_gb"],
    )
    logger.info("ROS 2: distro=%s · rclpy=%s", env["ros_distro"], env["rclpy"])
    declared = env["declared_target"]
    if declared:
        logger.info(
            "타깃 명세(config runtime): hw=%s · os=%s · python=%s · nav_sensor=%s",
            declared.get("target_hw"), declared.get("target_os"),
            declared.get("python_version"), declared.get("nav_sensor"),
        )
    c2_host = config.get("comms", {}).get("c2_host", "")
    if not c2_host or "CHANGE_ME" in c2_host:
        logger.error(
            "관제 PC IP 미설정 — TARCV_C2_HOST 환경 변수를 실제 C2 IP로 설정해야 "
            "통신/영상이 동작함 (현재값=%r)", c2_host)
    return env
