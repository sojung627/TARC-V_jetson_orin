"""config 로더 단위 테스트 — 실제 배포 config 2종의 무결성 + 검증 규칙."""
import copy
import os

import pytest

yaml = pytest.importorskip("yaml")   # pyyaml 없으면 이 파일만 건너뛴다

from src.utils.config_loader import load_config, validate_config

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_shipping_configs_load():
    """배포 동봉 config 2종이 항상 로드·검증을 통과해야 한다 — 오타 회귀 방지."""
    for name in ("config.yaml", "config_onboard.yaml"):
        config = load_config(os.path.join(ROOT_DIR, "configs", name))
        assert os.path.isabs(config["logging"]["save_dir"])
        assert os.path.isabs(config["maps"]["save_dir"])


def test_c2_host_environment_is_single_override(monkeypatch):
    monkeypatch.setenv("TARCV_C2_HOST", "10.0.0.42")
    config = load_config(os.path.join(ROOT_DIR, "configs", "config.yaml"))
    assert config["comms"]["c2_host"] == "10.0.0.42"
    assert config["comms"]["webrtc_signal_url"] == \
        "http://10.0.0.42:8889/tarc/whip"


def _valid_config():
    with open(os.path.join(ROOT_DIR, "configs", "config.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_missing_section_rejected():
    config = _valid_config()
    del config["failsafe"]
    with pytest.raises(ValueError, match="필수 절 누락"):
        validate_config(config)


def test_out_of_range_rejected():
    config = copy.deepcopy(_valid_config())
    config["teleop"]["deadman_timeout_sec"] = 30.0   # 데드맨 30초는 사고다
    with pytest.raises(ValueError, match="허용 범위"):
        validate_config(config)


def test_stop_pct_must_be_below_return_pct():
    config = copy.deepcopy(_valid_config())
    config["failsafe"]["battery_stop_pct"] = 30      # 복귀(25)보다 높은 정지 임계
    with pytest.raises(ValueError, match="battery_stop_pct"):
        validate_config(config)
