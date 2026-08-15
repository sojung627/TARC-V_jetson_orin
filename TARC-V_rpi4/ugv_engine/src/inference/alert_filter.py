"""경보 승격 필터 — 임계값 + 쿨다운 (기획서 6.4, kiosk gesture_filter 쿨다운 구조 준용).

탐지 → 경보 승격 규칙:
  · conf < conf_threshold 는 버린다 (통제관에게 소음을 보내지 않는다)
  · 같은 threat_type은 alert_cooldown_sec 안에 한 번만 승격 (중복 억제 —
    같은 침입자가 프레임마다 경보가 되면 진짜 경보가 묻힌다)
순수 로직 — vision_server의 AlertFilter와 같은 규약(단위 테스트 대상).
"""


class AlertFilter:
    """탐지 목록 → 승격된 경보 목록. update()를 추론 주기마다 부른다."""

    def __init__(self, conf_threshold, alert_cooldown_sec):
        self._conf_threshold = conf_threshold
        self._cooldown_sec = alert_cooldown_sec
        self._last_promoted_sec = {}   # threat_type -> 마지막 승격 시각

    def update(self, detections, now_sec):
        """detections: [{"label", "conf", "bbox"}] → 승격 경보 목록."""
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
