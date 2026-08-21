"""지도 생성 주행 보조 — SLAM 주행 후 maps/ 저장 (기획서 3.1).

    python3 scripts/record_map.py --map-id base_A

사용 절차 (Phase 2 — 기획서 10.1):
  1. slam_toolbox·Nav2를 켠 상태에서 이 스크립트 실행
     (/scan은 LDS LiDAR 드라이버가 발행 — turtlebot3 bringup, 기획서 0.3)
  2. C2 조이스틱(또는 teleop_twist_keyboard)으로 순찰 구역을 천천히 주행
  3. Enter를 누르면 maps/{map_id}.yaml + .pgm 저장
저장된 map_id는 DB Waypoints.map_id와 연결된다 (기획서 7.1 — 지도와 경로의 분리).
"""
import argparse
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

from src.utils.config_loader import load_config
from src.utils.logger import init_logging


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=os.path.join(ROOT_DIR, "configs", "config.yaml"))
    parser.add_argument("--map-id", required=True, help="저장할 지도 이름 (파일명)")
    args = parser.parse_args()

    config = load_config(args.config)
    init_logging(config)

    from src.navigation.ros_runtime import RosRuntime
    from src.navigation.slam_interface import SlamInterface

    ros = RosRuntime("ugv_map_recorder").start()
    if not ros.is_available:
        print("[FAIL] rclpy 없음 — 실기(ROS 2 Humble)에서 실행하세요")
        return 1
    slam = SlamInterface(config, ros)

    print(f"[INFO] SLAM 주행 시작 — 구역을 천천히 돈 뒤 Enter로 저장 (map_id={args.map_id})")
    input()
    ok = slam.save_map(args.map_id)
    ros.shutdown()
    if not ok:
        print("[FAIL] 저장 실패 — slam_toolbox 실행 여부·로그 확인")
        return 1
    print(f"[DONE] 저장 완료: maps/{args.map_id}.yaml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
