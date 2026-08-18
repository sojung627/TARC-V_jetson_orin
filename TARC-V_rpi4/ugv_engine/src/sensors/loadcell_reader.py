"""로드셀/HX711 측정값 Reader.

하드웨어가 없는 개발 환경에서는 DummyLoadCellReader를 사용하고,
실기 환경에서는 Hx711LoadCellReader를 사용한다.

실제 GPIO 핀 번호와 HX711 라이브러리는 장비 연결 후 확정한다.
"""

from src.utils.logger import get_logger

logger = get_logger("sensors")


class DummyLoadCellReader:
    """개발·테스트용 고정 로드셀 값."""

    def __init__(self, config):
        loadcell_cfg = config["loadcell"]
        self._dummy_value_kg = float(
            loadcell_cfg.get("dummy_value_kg", 0.0)
        )

    def read_kg(self):
        """현재 더미 무게를 kg 단위로 반환한다."""
        return self._dummy_value_kg


class Hx711LoadCellReader:
    """실제 HX711 Reader.

    GPIO 핀과 Jetson용 HX711 라이브러리는
    실제 장비 확인 후 연결한다.
    """

    def __init__(self, config):
        loadcell_cfg = config["loadcell"]

        self._data_pin = loadcell_cfg.get("data_pin")
        self._clock_pin = loadcell_cfg.get("clock_pin")
        self._scale_ratio = float(
            loadcell_cfg.get("scale_ratio", 1.0)
        )
        self._tare_offset = float(
            loadcell_cfg.get("tare_offset", 0.0)
        )

        self._hx711 = None

    def read_kg(self):
        """실제 센서값 읽기.

        하드웨어 연결 코드는 오늘 저녁 GPIO와 라이브러리 확인 후 작성한다.
        """
        if self._hx711 is None:
            raise RuntimeError(
                "HX711 하드웨어가 아직 초기화되지 않았습니다."
            )

        raw_value = float(self._hx711.get_raw_data_mean())

        return self.convert_raw_to_kg(raw_value)

    def convert_raw_to_kg(self, raw_value):
        """HX711 raw 값을 tare/scale 기준으로 kg로 변환한다."""

        if self._scale_ratio == 0:
            raise ValueError("loadcell.scale_ratio는 0일 수 없습니다.")

        calibrated_value = (
            float(raw_value) - self._tare_offset
        ) / self._scale_ratio

        return calibrated_value


def create_loadcell_reader(config):
    """config의 loadcell.source에 맞는 Reader를 생성한다."""

    loadcell_cfg = config["loadcell"]
    source = loadcell_cfg.get("source", "dummy")

    if source == "hx711":
        logger.info("HX711 로드셀 소스 사용")
        return Hx711LoadCellReader(config)

    logger.info("로드셀 더미 소스 사용")
    return DummyLoadCellReader(config)