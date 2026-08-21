"""배터리 잔량 읽기 — TurtleBot3 OpenCR /battery_state 구독 구현.

2026-08-14에는 측정 회로가 미정의라 더미만 있었다. 2026-08-18 플랫폼 확정
(TurtleBot3 + Jetson — 기획서 0.2)으로 OpenCR가 /battery_state
(sensor_msgs/BatteryState)를 제공하므로 RosBatteryReader를 구현하고 config
기본값을 ros로 전환했다. percentage가 유효하면 그대로 쓰고, 비어 있으면
(OpenCR 펌웨어는 voltage만 채우는 판이 있다) 전압 선형 근사로 환산한다.
rclpy 없는 개발 PC에서는 더미로 내려앉는다 — 하드웨어 없이 도는 원칙(기획서 3장 ④).
"""
import math
import time

from src.utils.logger import get_logger

logger = get_logger("safety")

NO_DATA_WARN_INTERVAL_SEC = 60.0   # /battery_state 무수신 경고 주기 — 로그 홍수 방지


def voltage_to_pct(voltage_v, v_empty, v_full):
    """전압 → 잔량 % 선형 근사 — LiPo 방전 곡선의 근사값 (실측 보정 대상)."""
    if v_full <= v_empty:
        raise ValueError(f"battery_v_full({v_full}) > battery_v_empty({v_empty}) 필요")
    ratio = (voltage_v - v_empty) / (v_full - v_empty)
    return max(0.0, min(100.0, ratio * 100.0))


class DummyBatteryReader:
    """더미 배터리 — 시작값에서 선형 감소(기본 0 = 고정). 개발 모드·리허설용."""

    def __init__(self, config, clock=time.monotonic):
        failsafe_cfg = config["failsafe"]
        self._start_pct = failsafe_cfg.get("dummy_start_pct", 100)
        self._drain_pct_per_min = failsafe_cfg.get("dummy_drain_pct_per_min", 0.0)
        self._clock = clock
        self._start_sec = clock()

    def read_pct(self):
        elapsed_min = (self._clock() - self._start_sec) / 60.0
        pct = self._start_pct - self._drain_pct_per_min * elapsed_min
        return max(0.0, min(100.0, pct))


class RosBatteryReader:
    """OpenCR /battery_state 최신값 → 잔량 %. 첫 수신 전에는 None.

    None은 정상 경로다 — FailsafeMonitor.update()는 battery_pct=None이면 배터리
    판정을 건너뛰고, telemetry는 battery_level: null로 내보낸다(DB 컬럼 nullable).
    무수신이 이어지면(OpenCR 미연결·bringup 미기동) 주기 제한 경고를 남긴다.
    """

    def __init__(self, config, ros_runtime, clock=time.monotonic):
        failsafe_cfg = config["failsafe"]
        self._v_full = failsafe_cfg["battery_v_full"]
        self._v_empty = failsafe_cfg["battery_v_empty"]
        voltage_to_pct(self._v_empty, self._v_empty, self._v_full)   # 경계 검증 — 기동 시점에 죽게
        self._ros = ros_runtime
        self._clock = clock
        self._last_warn_sec = clock()

    def read_pct(self):
        latest = self._ros.latest_battery()
        if latest is None:
            now_sec = self._clock()
            if now_sec - self._last_warn_sec >= NO_DATA_WARN_INTERVAL_SEC:
                self._last_warn_sec = now_sec
                logger.warning("/battery_state 무수신 — TurtleBot3 bringup(OpenCR 연결) "
                               "확인. 배터리 페일세이프가 동작하지 않는 상태다")
            return None

        pct, voltage_v = latest
        if pct is not None and math.isfinite(pct) and pct > 0.0:
            # ROS 규약은 0.0~1.0. 0~100으로 채우는 펌웨어도 있어 1.0 초과면 %로 본다
            return pct * 100.0 if pct <= 1.0 else min(100.0, pct)
        if voltage_v is not None and math.isfinite(voltage_v) and voltage_v > 0.0:
            return voltage_to_pct(voltage_v, self._v_empty, self._v_full)
        return None


def create_battery_reader(config, ros_runtime=None):
    """config failsafe.battery_source(dummy|ros)에 맞는 구현을 돌려준다."""
    source = config["failsafe"].get("battery_source", "dummy")
    if source == "ros":
        if ros_runtime is not None and ros_runtime.is_available:
            logger.info("배터리 소스: ROS /battery_state (TurtleBot3 OpenCR)")
            return RosBatteryReader(config, ros_runtime)
        logger.warning("battery_source: ros이나 rclpy 없음 — 더미로 폴백 (개발 모드)")
    else:
        logger.info("배터리 더미 소스 사용 (failsafe.battery_source: %s)", source)
    return DummyBatteryReader(config)
