"""CQB 수동 조종 — cmd_vel 반영 + 데드맨 타임아웃 (기획서 4.3·6.3).

순수 로직 + 주입된 발행 함수(publish_fn) 구조 — ROS 없이 단위 테스트 가능.
데드맨: deadman_timeout_sec 안에 cmd_vel이 안 오면 즉시 정지 명령을 발행한다
(조종 링크가 끊긴 채 마지막 속도로 계속 달리는 사고 방지 — 기획서 4.3).
"""
import time

from src.utils.logger import get_logger

logger = get_logger("navigation")


class TeleopController:
    """수동 조종 반영기. apply_cmd_vel()은 수신 스레드가, check_deadman()은
    감시 루프가 주기적으로 부른다."""

    def __init__(self, config, publish_fn, clock=time.monotonic):
        teleop_cfg = config["teleop"]
        self._deadman_timeout_sec = teleop_cfg["deadman_timeout_sec"]
        self._max_linear_mps = teleop_cfg.get("max_linear_mps",
                                              config["nav"]["max_speed_mps"])
        self._max_angular_rps = teleop_cfg.get("max_angular_rps", 1.5)
        self._publish_fn = publish_fn      # fn(linear_x_mps, angular_z_rps)
        self._clock = clock
        self._last_rx_sec = None
        self._is_moving = False
        self.is_active = False             # CQB 모드에서만 True — 상태기가 켠다

    def apply_cmd_vel(self, linear_x_mps, angular_z_rps):
        """조이스틱 명령 반영 — 상한 클램프 후 발행 (기획서 6.5 상한값)."""
        if not self.is_active:
            return   # CQB 밖에서 온 cmd_vel은 무시 — 상태기 단일 관문 원칙
        linear = max(-self._max_linear_mps, min(self._max_linear_mps, linear_x_mps))
        angular = max(-self._max_angular_rps, min(self._max_angular_rps, angular_z_rps))
        self._publish_fn(linear, angular)
        self._last_rx_sec = self._clock()
        self._is_moving = (linear != 0.0 or angular != 0.0)

    def check_deadman(self):
        """감시 주기마다 호출 — 타임아웃이면 정지 발행 후 True."""
        if not self.is_active or self._last_rx_sec is None:
            return False
        if (self._clock() - self._last_rx_sec) <= self._deadman_timeout_sec:
            return False
        if self._is_moving:
            self._publish_fn(0.0, 0.0)
            self._is_moving = False
            logger.warning("데드맨 타임아웃 %.1f초 — 즉시 정지 (제자리 유지)",
                           self._deadman_timeout_sec)
        return True

    def stop(self):
        """즉시 정지 발행 — 모드 이탈·페일세이프 공용."""
        self._publish_fn(0.0, 0.0)
        self._is_moving = False
