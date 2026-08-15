#!/usr/bin/env bash
# 단일 실행파일(run) 빌드 런처 — kiosk make_exe.bat 대응 (기획서 5.1)
# 실질 로직은 build_exe_helper.py 하나만 호출한다 (kiosk 방식 그대로)
set -e
cd "$(dirname "$0")/.."

if [ -f /opt/ros/humble/setup.bash ]; then
  # rclpy를 번들에 담으려면 빌드 시점에 ROS 환경이 잡혀 있어야 한다
  # shellcheck disable=SC1091
  source /opt/ros/humble/setup.bash
fi

python3 scripts/build_exe_helper.py
