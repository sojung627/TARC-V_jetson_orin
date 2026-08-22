"""임무 상태기 단위 테스트 — 허용 전이표(기획서 4.4 + CQB→RETURN 두절 확정) 검증."""
from src.mission.mission_manager import MissionManager, RobotStatus


def test_idle_to_patrol_and_cqb():
    mm = MissionManager()
    assert mm.current_status == RobotStatus.IDLE
    assert mm.request_mode(RobotStatus.PATROL)
    assert mm.current_status == RobotStatus.PATROL
    assert mm.request_mode(RobotStatus.CQB)          # 통제관 전환 명령
    assert mm.current_status == RobotStatus.CQB


def test_cqb_to_return_allowed():
    """2026-08-14 결정 — CQB 중 통신 두절도 RETURN (기획서 4.4 원안엔 배터리뿐)."""
    mm = MissionManager()
    mm.request_mode(RobotStatus.CQB)
    assert mm.request_mode(RobotStatus.RETURN)


def test_return_to_patrol_blocked():
    """RETURN 중 임무 직행 금지 — IDLE 복귀 후 재하달만 허용 (기획서 4.4)."""
    mm = MissionManager()
    mm.request_mode(RobotStatus.PATROL)
    mm.request_mode(RobotStatus.RETURN)
    assert not mm.can_transition(RobotStatus.PATROL)
    assert not mm.request_mode(RobotStatus.PATROL)
    assert mm.current_status == RobotStatus.RETURN
    assert mm.request_mode(RobotStatus.IDLE)
    assert mm.request_mode(RobotStatus.PATROL)


def test_error_requires_operator_reset():
    mm = MissionManager()
    mm.request_mode(RobotStatus.PATROL)
    mm.request_mode(RobotStatus.ERROR)
    assert not mm.request_mode(RobotStatus.PATROL)   # 리셋 없이 임무 불가
    assert mm.reset_from_error()
    assert mm.current_status == RobotStatus.IDLE


def test_on_enter_callback_fires():
    mm = MissionManager()
    seen = []
    mm.add_on_enter(RobotStatus.PATROL, lambda prev: seen.append(prev))
    mm.request_mode(RobotStatus.PATROL)
    assert seen == [RobotStatus.IDLE]


def test_same_mode_rerequest_is_noop_success():
    mm = MissionManager()
    mm.request_mode(RobotStatus.PATROL)
    assert mm.request_mode(RobotStatus.PATROL)
