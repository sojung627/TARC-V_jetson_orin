"""임무 상태기 — 모드 전환의 단일 관문 (기획서 3.1 ★·4.4).

모든 모드 전환은 request_mode() 하나만 통과한다 — 허용 전이표(TRANSITIONS)에
없는 전환은 거부된다. 상태 열거값은 DB Robots.status(기획서 7.1)와 동일 문자열.

RETURN·CQB→RETURN(통신 두절) 전이는 2026-08-14 사용자 결정 반영:
  · RETURN은 PDF 리스크 대응("자동 복귀를 상태 머신에 포함") — DB 열거값
    추가 필요 (기획서 11장 ①)
  · CQB 중 통신 두절도 마지막 연결 지점 복귀(4.5 준수) — 4.4 상태기 원안에는
    CQB→RETURN이 배터리뿐이었으나 사용자 확정으로 두절 전이 추가
"""
import threading

from src.utils.logger import get_logger

logger = get_logger("mission")


class RobotStatus:
    """DB Robots.status 열거값 (기획서 6.2 — RETURN은 확장분)."""
    IDLE = "IDLE"
    PATROL = "PATROL"
    CQB = "CQB"
    RETURN = "RETURN"
    ERROR = "ERROR"


class MissionType:
    """DB Missions.type 열거값 (기획서 6.2)."""
    PATROL = "PATROL"
    CQB = "CQB"


# 허용 전이표 (기획서 4.4 + CQB→RETURN 두절 확정)
TRANSITIONS = {
    RobotStatus.IDLE: {RobotStatus.PATROL, RobotStatus.CQB},
    RobotStatus.PATROL: {RobotStatus.CQB, RobotStatus.RETURN, RobotStatus.ERROR,
                         RobotStatus.IDLE},
    RobotStatus.CQB: {RobotStatus.PATROL, RobotStatus.RETURN, RobotStatus.ERROR,
                      RobotStatus.IDLE},
    RobotStatus.RETURN: {RobotStatus.IDLE, RobotStatus.ERROR},
    RobotStatus.ERROR: {RobotStatus.IDLE},   # 운용자 리셋만
}


class MissionManager:
    """임무 상태기 — 전환 단일 관문. on_enter 콜백으로 모드별 동작을 건다."""

    def __init__(self):
        self._status = RobotStatus.IDLE
        self._lock = threading.Lock()
        self._on_enter = {}      # status -> [fn(prev_status)]
        self.mission_id = None   # 진행 중 임무 — C2가 발급 (기획서 8.1)

    @property
    def current_status(self):
        return self._status

    def add_on_enter(self, status, fn):
        """status 진입 시 호출할 콜백 등록 — fn(prev_status)."""
        self._on_enter.setdefault(status, []).append(fn)

    def can_transition(self, mode):
        """부작용 없이 현재 상태에서 mode 진입 가능 여부를 확인한다."""
        with self._lock:
            return mode == self._status or mode in TRANSITIONS.get(self._status, set())

    def request_mode(self, mode):
        """모드 전환 요청 — 허용 전이만 통과. 성공 시 True."""
        with self._lock:
            prev = self._status
            if mode == prev:
                return True   # 동일 모드 재요청 — 무해
            if mode not in TRANSITIONS.get(prev, set()):
                logger.warning("전이 거부: %s -> %s (허용 전이 아님)", prev, mode)
                return False
            self._status = mode
        logger.info("상태 전환: %s -> %s", prev, mode)
        for fn in self._on_enter.get(mode, []):
            try:
                fn(prev)
            except Exception:
                logger.exception("on_enter 콜백 실패 (%s)", mode)
        return True

    def reset_from_error(self):
        """운용자 리셋 — ERROR에서만 IDLE로 (기획서 4.4)."""
        return self.request_mode(RobotStatus.IDLE) \
            if self._status == RobotStatus.ERROR else False
