"""CQB 수동 조종 단위 테스트 — 데드맨·클램프·활성 게이트 (기획서 4.3)."""
from src.navigation.teleop_controller import TeleopController

CONFIG = {"teleop": {"deadman_timeout_sec": 0.5,
                     "max_linear_mps": 0.5, "max_angular_rps": 1.5},
          "nav": {"max_speed_mps": 0.5}}


class FakeClock:
    def __init__(self):
        self.now = 10.0

    def __call__(self):
        return self.now


def make_teleop():
    published = []
    clock = FakeClock()
    teleop = TeleopController(CONFIG, lambda lin, ang: published.append((lin, ang)),
                              clock=clock)
    teleop.is_active = True
    return teleop, published, clock


def test_apply_publishes_clamped():
    teleop, published, _ = make_teleop()
    teleop.apply_cmd_vel(9.9, -9.9)
    assert published == [(0.5, -1.5)]   # 상한 클램프 (기획서 6.5)


def test_inactive_ignores_cmd_vel():
    """CQB 밖에서 온 cmd_vel은 무시 — 상태기 단일 관문 원칙."""
    teleop, published, _ = make_teleop()
    teleop.is_active = False
    teleop.apply_cmd_vel(0.3, 0.0)
    assert published == []


def test_deadman_publishes_stop_once():
    teleop, published, clock = make_teleop()
    teleop.apply_cmd_vel(0.3, 0.0)
    clock.now += 0.6                     # deadman_timeout_sec(0.5) 초과
    assert teleop.check_deadman()
    assert published[-1] == (0.0, 0.0)   # 즉시 정지 (제자리 유지 — 기획서 4.3)
    count = len(published)
    assert teleop.check_deadman()        # 계속 타임아웃 상태지만
    assert len(published) == count       # 정지 재발행은 안 한다 (한 번이면 충분)


def test_no_deadman_within_timeout():
    teleop, published, clock = make_teleop()
    teleop.apply_cmd_vel(0.3, 0.0)
    clock.now += 0.4
    assert not teleop.check_deadman()
    assert published == [(0.3, 0.0)]
