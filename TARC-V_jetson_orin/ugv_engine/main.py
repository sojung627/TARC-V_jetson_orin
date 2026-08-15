"""ugv_engine 공식 진입점 — TARC-V 탑재 엔진 구동 (기획서 3.1·4.1).

    ./run                      # 단일 실행파일 (scripts/make_executable.sh로 빌드)
    python3 main.py            # 개발 중 직접 실행 (scripts/run_linux.sh)
    python3 main.py --debug    # 로컬 미리보기 창을 켠 채 시작

ROS 2 Humble은 시스템 설치 전제(기획서 5.1) — `source /opt/ros/humble/setup.bash`
후 실행한다. rclpy가 없으면 항법·구동이 빠진 **개발 모드**로 기동한다
(카메라·통신·상태기만 동작 — 하드웨어 없는 단위 개발용. 실기는 반드시 ROS 위에서).

구조는 gesture_kiosk feat/hand_bend main.py 준용 — 단일 진입점 · CWD 고정 ·
config 로드 → 로깅 → 환경 리포트 → 파이프라인 기동 순서 동일.
"""
import argparse
import os
import sys
import time

PROCESS_START_SEC = time.monotonic()   # 시작 시간 계측 기점 — 임포트 비용 포함
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)   # systemd·수동 어느 경로에서 띄우든 config·maps 상대 경로 성립

from src.utils.config_loader import load_config
from src.utils.logger import get_logger, init_logging

DEFAULT_CONFIG_PATH = os.path.join(ROOT_DIR, "configs", "config.yaml")
DEBUG_WINDOW_NAME = "ugv_engine debug"


def run_debug_window_loop(state):
    """메인 스레드 창 루프 — --debug일 때만. q/ESC로 창만 닫고 엔진은 계속."""
    import cv2   # 미리보기 전용 — 창을 안 쓰는 실기 경로는 이 임포트를 안 탄다

    try:
        while state.is_running:
            frame = state.get_frame()
            if frame is not None:
                cv2.imshow(DEBUG_WINDOW_NAME, frame)
            key = cv2.waitKey(30) & 0xFF
            if key in (ord("q"), 27):   # 27 = ESC — 창만 닫는다 (엔진은 계속)
                cv2.destroyAllWindows()
                break
    except KeyboardInterrupt:
        state.is_running = False
    finally:
        cv2.destroyAllWindows()


def run_headless_loop(state):
    """창 없는 대기 루프 — 실기 기본 경로. Ctrl+C(또는 systemd stop)로 종료."""
    try:
        while state.is_running:
            time.sleep(0.5)
    except KeyboardInterrupt:
        state.is_running = False


def main():
    parser = argparse.ArgumentParser(description="TARC-V ugv_engine")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--debug", action="store_true",
                        help="로컬 미리보기 창을 켠 채 시작 (실기 점검용)")
    args = parser.parse_args()

    config = load_config(args.config)
    init_logging(config)
    logger = get_logger("main")
    logger.info("프로세스 기동 %.1f초 (인터프리터·경량 임포트)",
                time.monotonic() - PROCESS_START_SEC)

    from src.utils.env_report import log_environment
    log_environment(config)

    from src.pipeline.realtime_loop import run_pipeline
    state = run_pipeline(config)
    logger.info("엔진 구동 중 — 상태 IDLE·임무 명령 대기 (종료 Ctrl+C)")

    if args.debug:
        run_debug_window_loop(state)
        run_headless_loop(state)   # 창을 닫아도 엔진은 계속 돈다
    else:
        run_headless_loop(state)

    state.shutdown()
    logger.info("엔진 종료")


if __name__ == "__main__":
    main()
