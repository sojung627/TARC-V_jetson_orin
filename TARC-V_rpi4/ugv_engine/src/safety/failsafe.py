"""페일세이프 감시 — 통신 두절·배터리 임계 판정 (기획서 4.5).

FailsafeMonitor.update()는 판정만 한다(순수 로직 — 단위 테스트 대상).
판정에 따른 실제 동작(정지·복귀 주행·모드 전환)은 realtime_loop가 잇는다.

판정 규칙 (기획서 4.5 + 2026-08-14 결정):
  · battery_pct <= battery_stop_pct   → STOP   (그 자리 정지·경보)
  · battery_pct <= battery_return_pct → RETURN (reason=battery — 복귀 지점으로)
  · 링크 두절 link_timeout_sec 초과   → RETURN (reason=link_lost — 즉시 정지 후
    마지막 연결 지점으로 복귀. PATROL·CQB 공통 — CQB도 복귀로 사용자 확정)
"""
import time

from src.utils.logger import get_logger

logger = get_logger("safety")


class FailsafeAction:
    """판정 결과 열거값 (기획서 6.3)."""
    NONE = "NONE"
    STOP = "STOP"
    RETURN = "RETURN"


class FailsafeMonitor:
    """링크·배터리 감시 판정기. update()를 감시 주기로 호출한다."""

    def __init__(self, config, clock=time.monotonic):
        failsafe_cfg = config["failsafe"]
        self._link_timeout_sec = failsafe_cfg["link_timeout_sec"]
        self._battery_return_pct = failsafe_cfg["battery_return_pct"]
        self._battery_stop_pct = failsafe_cfg["battery_stop_pct"]
        self._clock = clock
        self._last_link_ok_sec = clock()
        self.last_reason = None   # "battery" | "battery_critical" | "link_lost"

    def update(self, link_ok, battery_pct):
        """현재 관측으로 판정 — FailsafeAction 반환. 동작은 호출자 몫."""
        now_sec = self._clock()
        if link_ok:
            self._last_link_ok_sec = now_sec

        if battery_pct is not None and battery_pct <= self._battery_stop_pct:
            self.last_reason = "battery_critical"
            return FailsafeAction.STOP

        if not link_ok and (now_sec - self._last_link_ok_sec) > self._link_timeout_sec:
            self.last_reason = "link_lost"
            return FailsafeAction.RETURN

        if battery_pct is not None and battery_pct <= self._battery_return_pct:
            self.last_reason = "battery"
            return FailsafeAction.RETURN

        self.last_reason = None
        return FailsafeAction.NONE

    def link_down_duration_sec(self):
        """링크 무응답 지속 시간 — 로그·텔레메트리 진단용."""
        return self._clock() - self._last_link_ok_sec
