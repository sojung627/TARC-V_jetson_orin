#!/usr/bin/env bash
# 개발 중 직접 실행 런처 (빌드 전 단계) — kiosk run_linux.sh 대응 (기획서 5.2)
#   ./scripts/run_linux.sh                # 관제측 추론 기본판
#   ./scripts/run_linux.sh --debug        # 미리보기 창
#   ./scripts/run_linux.sh --config configs/config_onboard.yaml   # 온보드 프리셋
set -e
cd "$(dirname "$0")/.."

if [ -f /opt/ros/humble/setup.bash ]; then
  # shellcheck disable=SC1091
  source /opt/ros/humble/setup.bash
else
  echo "[WARN] ROS 2 Humble 없음 — 항법·구동 꺼진 개발 모드로 기동합니다"
fi

exec python3 main.py "$@"
