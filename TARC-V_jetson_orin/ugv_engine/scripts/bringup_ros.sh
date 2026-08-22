#!/usr/bin/env bash
# TARC-V ROS 스택 일괄 기동 — tarcv_bringup.service가 부팅 시 실행 (기획서 5.1)
#
# TB3 구동계(OpenCR)·LDS-02·SLAM/Nav2를 한 프로세스 그룹으로 묶는다:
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

# 오늘 지도 파일이 없으면 mapping 모드가 기본이다. 저장 지도 기반 PATROL은
# map_server+AMCL이 포함된 localization 모드로 재기동해야 한다.
TARCV_NAV_MODE="${TARCV_NAV_MODE:-mapping}"
if [ "$TARCV_NAV_MODE" = "localization" ]; then
  if [ -z "${TARCV_MAP_YAML:-}" ] || [ ! -f "$TARCV_MAP_YAML" ]; then
    echo "[FAIL] localization에는 실제 TARCV_MAP_YAML 파일이 필요합니다"
    exit 2
  fi
  echo "[INFO] localization 기동 — map_server + AMCL + Nav2: $TARCV_MAP_YAML"
  ros2 launch nav2_bringup bringup_launch.py \
    slam:=False map:="$TARCV_MAP_YAML" &
elif [ "$TARCV_NAV_MODE" = "mapping" ]; then
  echo "[INFO] mapping 기동 — slam_toolbox + Nav2 (PATROL은 저장 지도 없음으로 거부됨)"
  ros2 launch nav2_bringup bringup_launch.py slam:=True &
else
  echo "[FAIL] TARCV_NAV_MODE는 mapping 또는 localization이어야 합니다: $TARCV_NAV_MODE"
  exit 2
fi

wait -n   # 둘 중 하나라도 내려가면
exit 1    # 전체 재기동 요청 (trap이 나머지를 정리한다)
