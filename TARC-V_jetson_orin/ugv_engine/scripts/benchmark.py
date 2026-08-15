"""기기 실측 벤치마크 — 캡처 FPS·JPEG 인코딩·(선택) 온보드 추론 지연 (기획서 3.1).

    python3 scripts/benchmark.py [--sec 10]

기획서의 성능 목표(프레임 채널 5 FPS · CQB 지연 500ms)를 코드가 아니라
**기기 실측**으로 판정하기 위한 도구다 — config 튜닝(해상도·fps) 근거를 만든다.
"""
import argparse
import os
import sys
import time

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

from src.utils.config_loader import load_config
from src.utils.logger import init_logging


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=os.path.join(ROOT_DIR, "configs", "config.yaml"))
    parser.add_argument("--sec", type=float, default=10.0)
    args = parser.parse_args()

    config = load_config(args.config)
    init_logging(config)

    import cv2
    from src.capture.camera_stream import CameraStream

    camera = CameraStream(config).start()
    quality = config["comms"]["jpeg_quality"]

    frame_count = 0
    encode_total_ms = 0.0
    seq = 0
    started = time.monotonic()
    while time.monotonic() - started < args.sec:
        frame, seq = camera.capture_new_frame(seq)
        t0 = time.monotonic()
        cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
        encode_total_ms += (time.monotonic() - t0) * 1000.0
        frame_count += 1
    elapsed = time.monotonic() - started
    camera.stop()

    print(f"[RESULT] 캡처+인코딩 {frame_count / elapsed:.1f} FPS "
          f"(캡처 스레드 자체 {camera.fps_meter.avg_fps:.1f} FPS · "
          f"JPEG 평균 {encode_total_ms / max(1, frame_count):.1f} ms)")
    print(f"[JUDGE] frame_send_fps={config['comms']['frame_send_fps']} 대비 "
          f"{'충분' if frame_count / elapsed >= config['comms']['frame_send_fps'] else '부족 — 해상도/품질 인하 필요'}")

    if config["vision"].get("onboard_enabled", False):
        from src.inference.onboard_detector import OnboardDetector
        detector = OnboardDetector(config)
        if detector.load():
            frame = None
            camera2 = CameraStream(config).start()
            frame = camera2.capture_frame()
            camera2.stop()
            t0 = time.monotonic()
            runs = 5
            for _ in range(runs):
                detector.detect(frame)
            per_infer_ms = (time.monotonic() - t0) * 1000.0 / runs
            print(f"[RESULT] 온보드 추론 평균 {per_infer_ms:.0f} ms/프레임 "
                  f"(목표 주기 {1000.0 / config['vision']['infer_fps']:.0f} ms)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
