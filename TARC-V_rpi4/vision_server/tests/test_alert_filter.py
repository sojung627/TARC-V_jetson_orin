"""경보 승격 필터 단위 테스트 — 엔진 쪽과 같은 규약 검증."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.postprocess.alert_filter import AlertFilter


def det(label, conf):
    return {"label": label, "conf": conf, "bbox": [0, 0, 10, 10]}


def test_threshold_and_cooldown():
    filt = AlertFilter(conf_threshold=0.5, alert_cooldown_sec=10.0)
    assert filt.update([det("PERSON", 0.4)], 0.0) == []
    assert len(filt.update([det("PERSON", 0.9)], 1.0)) == 1
    assert filt.update([det("PERSON", 0.9)], 5.0) == []
    assert len(filt.update([det("PERSON", 0.9)], 11.5)) == 1
