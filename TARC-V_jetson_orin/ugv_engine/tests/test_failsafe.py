"""페일세이프 판정 단위 테스트 — 링크 두절·배터리 임계 (기획서 4.5)."""
from src.safety.failsafe import FailsafeAction, FailsafeMonitor

CONFIG = {"failsafe": {"link_timeout_sec": 3.0,
                       "battery_return_pct": 25, "battery_stop_pct": 10}}


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def make_monitor():
    clock = FakeClock()
    return FailsafeMonitor(CONFIG, clock=clock), clock


def test_normal_returns_none():
    monitor, _ = make_monitor()
    assert monitor.update(link_ok=True, battery_pct=80) == FailsafeAction.NONE


def test_link_lost_after_timeout():
    monitor, clock = make_monitor()
    assert monitor.update(False, 80) == FailsafeAction.NONE   # 3초 전 — 아직 유예
    clock.now += 3.1
    assert monitor.update(False, 80) == FailsafeAction.RETURN
    assert monitor.last_reason == "link_lost"


def test_link_recovery_resets_timer():
    monitor, clock = make_monitor()
    monitor.update(False, 80)
    clock.now += 2.0
    monitor.update(True, 80)          # 회복 — 타이머 리셋
    clock.now += 2.0
    assert monitor.update(False, 80) == FailsafeAction.NONE   # 새 두절은 2초뿐


def test_battery_return_threshold():
    monitor, _ = make_monitor()
    assert monitor.update(True, 25) == FailsafeAction.RETURN
    assert monitor.last_reason == "battery"


def test_battery_critical_stop_beats_return():
    monitor, _ = make_monitor()
    assert monitor.update(True, 10) == FailsafeAction.STOP
    assert monitor.last_reason == "battery_critical"


def test_stop_beats_link_lost():
    """정지(그 자리) 판정이 복귀보다 우선 — 임계 배터리로 복귀 주행하면 방전 사고."""
    monitor, clock = make_monitor()
    monitor.update(False, 8)
    clock.now += 5.0
    assert monitor.update(False, 8) == FailsafeAction.STOP
