#!/usr/bin/env bash
# ugv_engine 의존성 설치 — Jetson Orin Nano (JetPack 6.x / Ubuntu 22.04) 용
# kiosk feat/think_linux setup_linux.sh 계열 이식 (기획서 5.2)
#   · ROS 2 Humble은 별도 설치 전제 (기획서 5.1) — 아래 안내만 출력
#   · JetPack 5(Ubuntu 20.04)는 Humble 불가 — README 특이사항 참고
set -e
cd "$(dirname "$0")/.."

echo "[INFO] TARC-V ugv_engine 설치 (Jetson Orin Nano · JetPack 6.x)"

if [ -f /etc/nv_tegra_release ]; then
  echo "[INFO] Jetson 감지: $(head -c 60 /etc/nv_tegra_release)"
else
  echo "[WARN] Jetson 환경이 아닌 것으로 보임 — 타깃 기기에서 실행하세요"
fi

if [ -z "$ROS_DISTRO" ]; then
  echo "[WARN] ROS_DISTRO 미설정 — ROS 2 Humble을 먼저 설치·source 하세요:"
  echo "       sudo apt install ros-humble-ros-base ros-humble-slam-toolbox ros-humble-navigation2 ros-humble-nav2-bringup"
  echo "       sudo apt install ros-humble-turtlebot3-bringup        # TB3 구동계(OpenCR cmd_vel)·/battery_state·LDS LiDAR 드라이버 포함"
  echo "       # LDS-02를 Jetson USB에 연결 — export LDS_MODEL=LDS-02 후 bringup (드라이버 ld08 — 기획서 0.3)"
  echo "       source /opt/ros/humble/setup.bash"
fi

# 시스템 패키지 — Jetson의 opencv는 JetPack 동봉(GStreamer 지원 빌드)을 우선 사용:
#   pip opencv-python은 GStreamer 미지원 빌드라 CSI(gst_pipeline) 경로가 죽는다
sudo apt-get update
sudo apt-get install -y python3-pip python3-opencv python3-yaml python3-numpy \
  v4l-utils

# 파이썬 의존 — 시스템 파이썬 직접 설치 (kiosk "가상환경 제거" 방침 준용)
# ⚠opencv-python은 위 이유로 제외하고, requirements.txt의 나머지만 설치한다
if [ -d "wheelhouse" ]; then
  echo "[INFO] 오프라인 wheelhouse 설치"
  pip3 install --no-index --find-links wheelhouse \
    -r <(grep -v '^opencv-python' requirements.txt)
else
  pip3 install -r <(grep -v '^opencv-python' requirements.txt)
fi

echo "[INFO] (선택) 온보드 추론 — config_onboard.yaml 사용 시:"
echo "       onnxruntime 또는 ultralytics + Jetson용 PyTorch(NVIDIA 배포 wheel) 필요."
echo "       https://developer.download.nvidia.com/compute/redist/jp/ 의"
echo "       JetPack 버전에 맞는 torch를 먼저 설치한 뒤: pip3 install ultralytics"

echo "[INFO] 자가 점검 실행"
python3 scripts/smoke_test.py || true

echo "[DONE] 설치 완료 — 실행: ./scripts/run_linux.sh  (빌드: ./scripts/make_executable.sh)"
