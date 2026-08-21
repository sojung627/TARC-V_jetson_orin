"""배터리 리더 단위 테스트 — ROS 없이 가짜 ros_runtime으로 (기획서 3장 원칙 ④).

RosBatteryReader는 OpenCR /battery_state의 두 채움 방식(percentage 유효 /
voltage만 유효)을 모두 해석해야 한다 — 펌웨어 판에 따라 다르다.
"""
import math

from src.safety.battery_reader import (DummyBatteryReader, RosBatteryReader,
                                       create_battery_reader, voltage_to_pct)

CONFIG = {"failsafe": {"battery_source": "ros",
                       "battery_v_full": 12.6, "battery_v_empty": 10.8,
                       "dummy_start_pct": 100, "dummy_drain_pct_per_min": 0.0}}


class FakeRosRuntime:
    def __init__(self, battery=None, is_available=True):
        self.is_available = is_available
        self._battery = battery

    def latest_battery(self):
        return self._battery


def test_voltage_to_pct_boundaries():
    assert voltage_to_pct(10.8, 10.8, 12.6) == 0.0
    assert voltage_to_pct(12.6, 10.8, 12.6) == 100.0
    assert abs(voltage_to_pct(11.7, 10.8, 12.6) - 50.0) < 1e-9
    assert voltage_to_pct(9.0, 10.8, 12.6) == 0.0      # 하한 클램프
    assert voltage_to_pct(13.0, 10.8, 12.6) == 100.0   # 상한 클램프


def test_ros_reader_none_before_first_message():
    reader = RosBatteryReader(CONFIG, FakeRosRuntime(battery=None))
    assert reader.read_pct() is None


def test_ros_reader_percentage_ratio_scale():
    """ROS 규약(0.0~1.0)의 percentage는 %로 환산한다."""
    reader = RosBatteryReader(CONFIG, FakeRosRuntime(battery=(0.82, 11.9)))
    assert abs(reader.read_pct() - 82.0) < 1e-9


def test_ros_reader_percentage_already_percent():
    """0~100으로 채우는 펌웨어 — 1.0 초과면 이미 %로 본다."""
    reader = RosBatteryReader(CONFIG, FakeRosRuntime(battery=(82.0, 11.9)))
    assert reader.read_pct() == 82.0


def test_ros_reader_falls_back_to_voltage():
    """percentage가 NaN(미제공)이면 전압 선형 근사로 환산한다."""
    reader = RosBatteryReader(CONFIG, FakeRosRuntime(battery=(float("nan"), 11.7)))
    assert abs(reader.read_pct() - 50.0) < 1e-9


def test_ros_reader_all_invalid_returns_none():
    reader = RosBatteryReader(CONFIG, FakeRosRuntime(battery=(float("nan"), 0.0)))
    assert reader.read_pct() is None


def test_create_falls_back_to_dummy_without_ros():
    """battery_source: ros라도 rclpy 없는 개발 PC에서는 더미로 내려앉는다."""
    reader = create_battery_reader(CONFIG, FakeRosRuntime(is_available=False))
    assert isinstance(reader, DummyBatteryReader)
    assert reader.read_pct() == 100


def test_create_uses_ros_when_available():
    reader = create_battery_reader(CONFIG, FakeRosRuntime(battery=(0.5, 11.7)))
    assert isinstance(reader, RosBatteryReader)
    assert abs(reader.read_pct() - 50.0) < 1e-9
