"""vision_server — 관제측 비전 추론 서버 (FastAPI, 기획서 2.1·6.4).

역할(PDF 15p 확정): 카메라 프레임을 받아 YOLOv8n 추론을 수행하고, 임계값을
넘는 탐지만 경보로 승격시켜 백엔드(c2_server)에 전달. 추론 부하를 별도
프로세스로 격리한다.

    uvicorn main:app --host 0.0.0.0 --port 8001
  또는
    python3 main.py

프레임 수신: ws://:8001/frames — ugv_engine frame_sender와 규약 공유:
    [4바이트 big-endian 헤더 길이][JSON 헤더(robot_id, ts)][JPEG 바이트]
"""
import json
import os
import struct
import sys
import time

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT_DIR)

import numpy as np
import yaml
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from src.api.alerts import promote_alert
from src.inference.object_detector import ObjectDetector
from src.postprocess.alert_filter import AlertFilter

CONFIG_PATH = os.path.join(ROOT_DIR, "configs", "config.yaml")

with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    CONFIG = yaml.safe_load(f)

app = FastAPI(title="TARC-V vision_server")

# 스냅샷 정적 제공 — 경보 image_url이 이 서버를 가리킨다 (src/api/alerts.py)
from fastapi.staticfiles import StaticFiles
SNAPSHOT_DIR = os.path.join(ROOT_DIR, "snapshots")
os.makedirs(SNAPSHOT_DIR, exist_ok=True)
app.mount("/snapshots", StaticFiles(directory=SNAPSHOT_DIR), name="snapshots")

detector = ObjectDetector(CONFIG)
alert_filter = AlertFilter(CONFIG["inference"]["conf_threshold"],
                           CONFIG["inference"]["alert_cooldown_sec"])


def unpack_frame(payload):
    """프레임 채널 바이너리 언패킹 — (header dict, jpeg bytes). 규약은 모듈 독스트링."""
    header_len = struct.unpack(">I", payload[:4])[0]
    header = json.loads(payload[4:4 + header_len].decode("utf-8"))
    return header, payload[4 + header_len:]


@app.on_event("startup")
def _load_model():
    detector.load()


@app.get("/health")
def health():
    return {"status": "ok", "model_loaded": detector.is_loaded}


@app.websocket("/frames")
async def frames_endpoint(ws: WebSocket):
    """PATROL 프레임 수신 → 추론 → 경보 승격 (기획서 4.2)."""
    import cv2
    await ws.accept()
    try:
        while True:
            payload = await ws.receive_bytes()
            header, jpeg = unpack_frame(payload)
            frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8),
                                 cv2.IMREAD_COLOR)
            if frame is None:
                continue
            detections = detector.detect(frame)
            for alert in alert_filter.update(detections, time.monotonic()):
                promote_alert(CONFIG, header["robot_id"], alert, frame)
    except WebSocketDisconnect:
        pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=CONFIG["server"]["port"])
