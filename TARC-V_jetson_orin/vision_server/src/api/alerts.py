"""경보 승격 처리 — 스냅샷 저장 → image_url 생성 → c2_server 전달 (기획서 6.4).

"모든 Alert는 스냅샷 image_url을 동반한다" (기획서 7.1 ✅ — 사후 오탐 검증 근거).
스냅샷은 vision_server 로컬 snapshots/에 저장하고, c2_server가 정적 제공하는
경로가 아니라 **vision_server 자체 경로**를 image_url로 쓴다 — 추론·영상 경로
분리 원칙(기획서 9장)과 일관되게 파일도 만든 쪽이 갖는다.
"""
import datetime
import logging
import os
import urllib.request
import json

logger = logging.getLogger("vision.alerts")


def promote_alert(config, robot_id, alert, frame):
    """스냅샷 저장 + c2_server POST /internal/alerts. 실패해도 추론 루프는 계속."""
    import cv2

    snapshot_dir = os.path.join(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))), "snapshots")
    os.makedirs(snapshot_dir, exist_ok=True)

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"alert_{robot_id}_{alert['label']}_{stamp}.jpg"
    filepath = os.path.join(snapshot_dir, filename)
    cv2.imwrite(filepath, frame)
    image_url = f"http://{config['server']['host']}:{config['server']['port']}" \
                f"/snapshots/{filename}"

    payload = json.dumps({
        "robot_id": robot_id,
        "threat_type": alert["label"],
        "image_url": image_url,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }).encode("utf-8")
    try:
        request = urllib.request.Request(
            config["c2"]["alerts_url"], data=payload,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=3.0):
            pass
        logger.warning("경보 승격: %s conf=%.2f -> %s",
                       alert["label"], alert["conf"], image_url)
    except Exception as exc:
        logger.error("c2_server 경보 전달 실패(스냅샷은 보존됨 %s): %s",
                     filepath, exc)
