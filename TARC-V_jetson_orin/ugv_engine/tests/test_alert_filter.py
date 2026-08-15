"""경보 승격 필터 단위 테스트 — 임계값·쿨다운 (기획서 6.4)."""
from src.inference.alert_filter import AlertFilter


def det(label, conf):
    return {"label": label, "conf": conf, "bbox": [0, 0, 10, 10]}


def test_below_threshold_dropped():
    filt = AlertFilter(conf_threshold=0.5, alert_cooldown_sec=10.0)
    assert filt.update([det("PERSON", 0.4)], now_sec=0.0) == []


def test_promote_then_cooldown():
    filt = AlertFilter(0.5, 10.0)
    assert len(filt.update([det("PERSON", 0.9)], 0.0)) == 1
    assert filt.update([det("PERSON", 0.9)], 5.0) == []          # 쿨다운 중 — 억제
    assert len(filt.update([det("PERSON", 0.9)], 10.5)) == 1     # 쿨다운 경과 — 재승격


def test_cooldown_is_per_threat_type():
    """PERSON 쿨다운 중이어도 WEAPON은 즉시 승격 — 유형별 독립 (더 위중한 경보)."""
    filt = AlertFilter(0.5, 10.0)
    filt.update([det("PERSON", 0.9)], 0.0)
    promoted = filt.update([det("WEAPON", 0.8)], 1.0)
    assert [p["label"] for p in promoted] == ["WEAPON"]
