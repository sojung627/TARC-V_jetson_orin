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
    """ROS BatteryState 값을 RosRuntime에서 읽어 사용하는 실기용 Reader."""

    def __init__(self, ros_runtime):
        if ros_runtime is None:
            raise ValueError("RosBatteryReader에는 ros_runtime이 필요합니다.")

        self._ros_runtime = ros_runtime
        self._last_valid_pct = 100.0

    def read_pct(self):
        """최신 배터리 잔량을 0~100 범위로 반환한다.

        아직 BatteryState가 한 번도 들어오지 않았다면
        마지막 정상값을 유지한다.
        """

        battery_pct = self._ros_runtime.latest_battery_pct()

        if battery_pct is None:
            return self._last_valid_pct

        self._last_valid_pct = max(0.0, min(100.0, battery_pct))
        return self._last_valid_pct


# class RosBatteryReader:
#     """ROS /battery_state(sensor_msgs/BatteryState) 구독 — 실기용 자리.

#     TODO(실기): 배터리 회로 확정 후 ros_runtime에 구독 추가하고 여기서 최신값을
#     돌려준다. 확정 전에는 생성만 해도 예외 — 실수로 실기 없이 못 켜게.
#     """

#     def __init__(self, ros_runtime):
#         raise NotImplementedError(
#             "battery_source: ros는 배터리 회로 확정 후 구현 (docs/TODO.md)")


def create_battery_reader(config, ros_runtime=None):
    """config failsafe.battery_source(dummy|ros)에 맞는 구현을 돌려준다."""
    source = config["failsafe"].get("battery_source", "dummy")
    if source == "ros":
        return RosBatteryReader(ros_runtime)
    logger.info("배터리 더미 소스 사용 — 실기 회로 확정 전 (failsafe.battery_source)")
    return DummyBatteryReader(config)
