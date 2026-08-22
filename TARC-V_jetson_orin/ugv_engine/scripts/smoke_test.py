"""설치 직후 자가 점검 — 하드웨어 없이 모듈·설정 무결성만 확인한다 (기획서 3.1).

    python3 scripts/smoke_test.py

통과 기준: config 2종 로드·검증 OK + 전 모듈 임포트 OK. rclpy·카메라는
없어도 통과(개발 모드) — 있으면 가용 여부를 함께 출력한다.
"""
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

CHECK_MODULES = (
    "src.utils.config_loader", "src.utils.logger", "src.utils.env_report",
    "src.capture.camera_stream", "src.mission.mission_manager",
    "src.safety.failsafe", "src.safety.battery_reader",
    "src.navigation.ros_runtime", "src.navigation.teleop_controller",
    "src.navigation.slam_interface", "src.navigation.nav_controller",
    "src.comms.telemetry_sender", "src.comms.command_receiver",
    "src.comms.frame_sender", "src.comms.video_streamer",
    "src.inference.alert_filter", "src.pipeline.realtime_loop",
)


def main():
    failures = []

    for name in ("config.yaml", "config_onboard.yaml"):
        try:
            from src.utils.config_loader import load_config
            load_config(os.path.join(ROOT_DIR, "configs", name))
            print(f"[OK] configs/{name} 로드·검증")
        except Exception as exc:
            failures.append(f"configs/{name}: {exc}")
            print(f"[FAIL] configs/{name}: {exc}")

    for module_name in CHECK_MODULES:
        try:
            __import__(module_name)
            print(f"[OK] import {module_name}")
        except Exception as exc:
            failures.append(f"{module_name}: {exc}")
            print(f"[FAIL] import {module_name}: {exc}")

    for required, hint in (("cv2", "OpenCV — 카메라 입력"),
                           ("websocket", "websocket-client — C2 통신"),
                           ("aiortc", "WebRTC — PATROL/CQB 영상"),
                           ("onnxruntime", "향후 자체 ONNX 검증")):
        try:
            __import__(required)
            print(f"[OK] (필수) {required} 가용 — {hint}")
        except ImportError:
            failures.append(f"필수 패키지 없음: {required}")
            print(f"[FAIL] (필수) {required} 없음 — {hint}")

    for optional, hint in (("rclpy", "ROS 2 — 실기 필수 (기획서 5.1)"),
                           ("ultralytics", "온보드 추론(선택 · AGPL 유의)")):
        try:
            __import__(optional)
            print(f"[OK] (선택) {optional} 가용 — {hint}")
        except ImportError:
            print(f"[--] (선택) {optional} 없음 — {hint}")

    if failures:
        print(f"\n[FAIL] 자가 점검 실패 {len(failures)}건")
        return 1
    print("\n[DONE] 자가 점검 통과 — 실기 연결은 run_linux.sh로 확인")
    return 0


if __name__ == "__main__":
    sys.exit(main())
