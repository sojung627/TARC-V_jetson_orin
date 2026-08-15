"""배터리 잔량 읽기 — 측정 회로가 기획 미정의라 인터페이스로 추상화한다.

⚠기획서에 battery_pct의 출처가 없다(2026-08-14 검토에서 확인 — docs/TODO.md):
RPi4·Jetson 모두 배터리 ADC가 없어 별도 회로(예: TurtleBot3 OpenCR, INA219
모듈)가 필요하다. 실기 확정 전까지 DummyBatteryReader(고정/선형 감소)로 돌리고,
확정되면 read_pct()만 맞는 구현으로 갈아끼운다 (config failsafe.battery_source).
"""
import time

from src.utils.logger import get_logger

logger = get_logger("safety")


class DummyBatteryReader:
    """더미 배터리 — 시작값에서 선형 감소(기본 0 = 고정). 실기 전 개발·테스트용."""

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
    """ROS /battery_state(sensor_msgs/BatteryState) 구독 — 실기용 자리.

    TODO(실기): 배터리 회로 확정 후 ros_runtime에 구독 추가하고 여기서 최신값을
    돌려준다. 확정 전에는 생성만 해도 예외 — 실수로 실기 없이 못 켜게.
    """

    def __init__(self, ros_runtime):
        raise NotImplementedError(
            "battery_source: ros는 배터리 회로 확정 후 구현 (docs/TODO.md)")


def create_battery_reader(config, ros_runtime=None):
    """config failsafe.battery_source(dummy|ros)에 맞는 구현을 돌려준다."""
    source = config["failsafe"].get("battery_source", "dummy")
    if source == "ros":
        return RosBatteryReader(ros_runtime)
    logger.info("배터리 더미 소스 사용 — 실기 회로 확정 전 (failsafe.battery_source)")
    return DummyBatteryReader(config)
