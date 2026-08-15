"""경보 승격 필터 — 임계값 + 쿨다운 (기획서 6.4, kiosk gesture_filter 쿨다운 준용).

ugv_engine의 src/inference/alert_filter.py와 같은 규약 — 관제측/온보드 어느
경로로 탐지돼도 승격 규칙이 같아야 통제관 화면의 경보 밀도가 일정하다.
"""


class AlertFilter:
    """탐지 목록 → 승격된 경보 목록. update()를 추론 주기마다 부른다."""

    def __init__(self, conf_threshold, alert_cooldown_sec):
        self._conf_threshold = conf_threshold
        self._cooldown_sec = alert_cooldown_sec
        self._last_promoted_sec = {}   # threat_type -> 마지막 승격 시각

    def update(self, detections, now_sec):
        promoted = []
        for det in detections:
            if det["conf"] < self._conf_threshold:
                continue
            last = self._last_promoted_sec.get(det["label"])
            if last is not None and (now_sec - last) < self._cooldown_sec:
                continue
            self._last_promoted_sec[det["label"]] = now_sec
            promoted.append(det)
        return promoted
