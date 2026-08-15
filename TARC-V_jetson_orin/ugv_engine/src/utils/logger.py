"""로깅 설정 — stderr·회전 파일 전용, stdout 미사용 (기획서 3장 원칙 ⑤).

gesture_kiosk logger 이식. 포맷 예:
    [2026-08-14 14:03:22] [INFO] [mission] 상태 전환: IDLE -> PATROL
콘솔(stderr)은 console_level(기본 WARNING)부터만 찍고, 파일은 level(INFO)
그대로 남긴다 — 실기 추적 기록은 유지하면서 콘솔 소음을 없앤다.
"""
import logging
import logging.handlers
import os

LOG_FORMAT = "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
LOG_FILE_NAME = "ugv_engine.log"
ROTATE_MAX_BYTES = 5 * 1024 * 1024   # 회전 로그(기획서 3.1 logs/) — 5MB × 5개
ROTATE_BACKUP_COUNT = 5


def init_logging(config):
    """logging 루트를 config(logging.level / console_level / save_dir)로 초기화한다."""
    logging_cfg = config["logging"]
    level_name = logging_cfg["level"]
    console_level_name = logging_cfg.get("console_level", level_name)
    save_dir = logging_cfg["save_dir"]
    os.makedirs(save_dir, exist_ok=True)

    console_handler = logging.StreamHandler()   # 기본 stderr — stdout은 안 쓴다
    console_handler.setLevel(getattr(logging, console_level_name))
    file_handler = logging.handlers.RotatingFileHandler(
        os.path.join(save_dir, LOG_FILE_NAME), encoding="utf-8",
        maxBytes=ROTATE_MAX_BYTES, backupCount=ROTATE_BACKUP_COUNT)
    logging.basicConfig(
        level=getattr(logging, level_name),
        format=LOG_FORMAT,
        datefmt=DATE_FORMAT,
        handlers=[console_handler, file_handler],
        force=True,
    )


def get_logger(module_name):
    """모듈 이름표가 붙은 로거를 돌려준다 (예: get_logger("mission"))."""
    return logging.getLogger(module_name)
