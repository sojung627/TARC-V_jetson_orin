"""하드웨어/산출물 부재 시 안전하게 거부되는 경로."""
import builtins
import json
import sys
import types

import yaml

from src.comms.command_receiver import CommandReceiver
from src.comms.video_streamer import VideoStreamer
from src.inference.onboard_detector import OnboardDetector
from src.navigation.nav_controller import NavController
from src.navigation.slam_interface import SlamInterface


def _config(tmp_path):
    return {
        "robot": {"robot_id": 1},
        "maps": {"save_dir": str(tmp_path)},
        "nav": {"patrol_loop": True, "map_frame": "map"},
        "comms": {
            "c2_host": "127.0.0.1", "c2_port": 8000,
            "webrtc_signal_url": "http://127.0.0.1:8889/tarc/whip",
        },
        "vision": {
            "backend": "onnx", "model_path": str(tmp_path / "model.onnx"),
            "class_map": {"person": "PERSON"},
        },
    }


class NoRos:
    is_available = False

    def latest_map_pose(self):
        return None


def test_missing_map_is_rejected(tmp_path):
    assert SlamInterface(_config(tmp_path), NoRos()).load_map("missing") is None


def test_map_server_missing_is_rejected(tmp_path, monkeypatch):
    (tmp_path / "demo.pgm").write_bytes(b"P5\n1 1\n255\n\0")
    (tmp_path / "demo.yaml").write_text(yaml.safe_dump({
        "image": "demo.pgm", "resolution": 0.05, "origin": [0, 0, 0],
        "negate": 0, "occupied_thresh": 0.65, "free_thresh": 0.25,
    }), encoding="utf-8")

    class LoadMap:
        class Request:
            map_url = ""

        class Response:
            RESULT_SUCCESS = 0

    srv_module = types.ModuleType("nav2_msgs.srv")
    srv_module.LoadMap = LoadMap
    monkeypatch.setitem(sys.modules, "nav2_msgs", types.ModuleType("nav2_msgs"))
    monkeypatch.setitem(sys.modules, "nav2_msgs.srv", srv_module)

    class Client:
        def wait_for_service(self, timeout_sec):
            return False

    ros = types.SimpleNamespace(
        is_available=True,
        node=types.SimpleNamespace(create_client=lambda *_: Client()),
    )
    assert SlamInterface(_config(tmp_path), ros).load_map("demo") is None


def test_nav2_unavailable_does_not_start_patrol(tmp_path):
    nav = NavController(_config(tmp_path), NoRos())
    assert not nav.start_patrol([(1, 0.0, 0.0)])


def test_missing_onnx_only_disables_detector(tmp_path):
    detector = OnboardDetector(_config(tmp_path))
    assert not detector.load()
    assert detector.detect(object()) == []


def test_mission_failure_produces_ack(tmp_path):
    receiver = CommandReceiver(_config(tmp_path))
    receiver.on_mission_start(lambda *_: {
        "ok": False, "error": "지도 로드 실패", "status": "IDLE",
    })
    ack = receiver._dispatch(json.dumps({
        "type": "mission_start", "request_id": "req-1", "mission_id": 7,
        "mission_type": "PATROL", "map_id": "missing",
        "waypoints": [[1, 0.0, 0.0]],
    }))
    assert ack == {
        "type": "mission_ack", "request_id": "req-1", "mission_id": 7,
        "robot_id": 1, "ok": False, "status": "IDLE",
        "error": "지도 로드 실패",
    }


def test_webrtc_dependency_missing_is_nonfatal(tmp_path, monkeypatch):
    real_import = builtins.__import__

    def import_without_aiortc(name, *args, **kwargs):
        if name == "aiortc":
            raise ImportError("test")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_aiortc)
    streamer = VideoStreamer(_config(tmp_path), lambda: None)
    assert not streamer.start_stream()
    assert streamer.connection_status == "unavailable"


def test_pose_uses_map_frame_not_odom(tmp_path):
    ros = types.SimpleNamespace(
        latest_map_pose=lambda: (1.0, 2.0, 0.3),
        latest_odom=lambda: (99.0, 99.0, 0.0),
    )
    assert SlamInterface(_config(tmp_path), ros).get_pose() == (1.0, 2.0, 0.3)
