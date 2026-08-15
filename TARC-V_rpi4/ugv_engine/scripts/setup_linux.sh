#!/usr/bin/env bash
# ugv_engine 의존성 설치 — Raspberry Pi 4 (Ubuntu 22.04 arm64) 용
# kiosk feat/think_linux setup_linux.sh 계열 이식 (기획서 5.2)
#   · ROS 2 Humble은 별도 설치 전제 (기획서 5.1) — 아래 안내만 출력
#   · 오프라인 설치: wheelhouse/ 폴더가 있으면 그쪽에서만 설치
set -e
cd "$(dirname "$0")/.."

echo "[INFO] TARC-V ugv_engine 설치 (RPi4 · Ubuntu 22.04)"

if [ -z "$ROS_DISTRO" ]; then
  echo "[WARN] ROS_DISTRO 미설정 — ROS 2 Humble을 먼저 설치·source 하세요:"
  echo "       sudo apt install ros-humble-ros-base ros-humble-slam-toolbox ros-humble-navigation2 ros-humble-nav2-bringup"
  echo "       source /opt/ros/humble/setup.bash"
fi

# 시스템 패키지 — opencv는 pip보다 apt가 RPi에서 안정적
sudo apt-get update
sudo apt-get install -y python3-pip python3-opencv python3-yaml python3-numpy \
  v4l-utils

# 파이썬 의존 — 시스템 파이썬 직접 설치 (kiosk "가상환경 제거" 방침 준용)
if [ -d "wheelhouse" ]; then
  echo "[INFO] 오프라인 wheelhouse 설치"
  pip3 install --no-index --find-links wheelhouse -r requirements.txt
else
  pip3 install -r requirements.txt
fi

echo "[INFO] 자가 점검 실행"
python3 scripts/smoke_test.py || true

echo "[DONE] 설치 완료 — 실행: ./scripts/run_linux.sh  (빌드: ./scripts/make_executable.sh)"
