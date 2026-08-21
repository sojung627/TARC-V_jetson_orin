#!/usr/bin/env bash
# TARC-V ROS 스택 일괄 기동 — tarcv_bringup.service가 부팅 시 실행 (기획서 5.1)
#
# TB3 구동계(OpenCR)·LDS-02·SLAM·Nav2를 한 프로세스 그룹으로 묶는다:
# 하나라도 죽으면 전체를 내리고 종료 코드 1 → systemd가 통째로 재기동한다
# (일부만 살아 있는 반쪽 상태로 엔진이 도는 것을 막는다).
#
# ⚠실기 미검증 (Phase 2): SLAM 상시 구성·Nav2 launch 인자·대기 시간은
#   실기에서 확정한다 (docs/TODO.md).
set -e
source /opt/ros/humble/setup.bash

export TURTLEBOT3_MODEL=burger   # Burger 확정 (2026-08-18 실물 확인)
export LDS_MODEL=LDS-02          # 실물 확정 (2026-08-18) — ld08 드라이버

cleanup() { kill 0 2>/dev/null || true; }
trap cleanup EXIT TERM INT

# TB3 구동계(cmd_vel 구독·odom/battery_state 발행) + LDS-02(/scan 발행)
ros2 launch turtlebot3_bringup robot.launch.py &
sleep 5                          # OpenCR·LDS 초기화 대기 — 실측 보정 대상

# SLAM 상시 (기획서 4.3 — CQB 실시간 맵핑·PATROL 위치 추정 공용)
ros2 launch slam_toolbox online_async_launch.py &
sleep 3

# Nav2 (지도는 SLAM이 제공)
ros2 launch nav2_bringup navigation_launch.py &

wait -n   # 셋 중 하나라도 내려가면
exit 1    # 전체 재기동 요청 (trap이 나머지를 정리한다)
