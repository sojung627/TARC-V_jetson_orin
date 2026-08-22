"""configs/config.yaml 로더 — 설정값은 반드시 이 모듈을 거쳐 읽는다 (기획서 3장 원칙 ②).

gesture_kiosk config_loader 이식 + 필수 키·범위 검증 추가: 실기에서 오타 난
config로 조용히 이상 동작하는 것보다 기동 시점에 명확히 죽는 쪽이 낫다.
"""
import os

import yaml

# 최상위 필수 절 — 하나라도 빠지면 기동 거부
REQUIRED_SECTIONS = ("robot", "camera", "nav", "teleop", "failsafe",
                     "vision", "comms", "logging")

# (절, 키, 하한, 상한) — 범위를 벗어나면 기동 거부. 단위 접미사는 기획서 6.1
RANGE_RULES = (
    ("teleop", "deadman_timeout_sec", 0.1, 5.0),
    ("failsafe", "link_timeout_sec", 0.5, 60.0),
    ("failsafe", "battery_return_pct", 5, 90),
    ("failsafe", "battery_stop_pct", 1, 50),
    ("nav", "max_speed_mps", 0.05, 2.0),
    ("comms", "telemetry_hz", 1, 30),
    ("comms", "frame_send_fps", 1, 30),
    ("comms", "jpeg_quality", 10, 100),
)


def load_config(config_path):
    """YAML 설정을 dict로 읽고 검증한 뒤, 상대 경로를 프로젝트 루트 기준 절대 경로로 바꾼다."""
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    validate_config(config)

    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(config_path)))
    config["root_dir"] = root_dir
    config["logging"]["save_dir"] = os.path.join(root_dir, config["logging"]["save_dir"])
    config["maps"]["save_dir"] = os.path.join(root_dir, config["maps"]["save_dir"])
    if config["vision"].get("model_path"):
        config["vision"]["model_path"] = os.path.join(
            root_dir, config["vision"]["model_path"])

    # 관제 PC 주소는 두 YAML에 복제하지 않고 환경 변수 하나로 덮어쓸 수 있다.
    # 실제 LAN 주소 확정 전 기본값은 YAML의 명시적 placeholder를 그대로 사용한다.
    comms = config["comms"]
    comms["c2_host"] = os.environ.get("TARCV_C2_HOST", comms["c2_host"])
    comms["webrtc_signal_url"] = (
        f"http://{comms['c2_host']}:{comms.get('webrtc_port', 8889)}/"
        f"{comms.get('webrtc_stream', 'tarc')}/whip"
    )
    return config


def validate_config(config):
    """필수 절 존재 + 수치 범위 검증. 위반 시 ValueError — 기동 시점에 바로 죽는다."""
    missing = [s for s in REQUIRED_SECTIONS if s not in config]
    if missing:
        raise ValueError(f"config 필수 절 누락: {missing}")

    for section, key, low, high in RANGE_RULES:
        value = config[section].get(key)
        if value is None:
            raise ValueError(f"config {section}.{key} 누락")
        if not (low <= value <= high):
            raise ValueError(
                f"config {section}.{key}={value} — 허용 범위 [{low}, {high}] 밖")

    if config["failsafe"]["battery_stop_pct"] >= config["failsafe"]["battery_return_pct"]:
        raise ValueError("failsafe: battery_stop_pct는 battery_return_pct보다 작아야 한다 "
                         "(정지 임계 < 복귀 임계)")
