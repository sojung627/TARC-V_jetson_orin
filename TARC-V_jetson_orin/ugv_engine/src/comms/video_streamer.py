"""CQB WebRTC 송출 — 실시간 저지연 영상 (기획서 8.2 webrtc://server/stream).

aiortc로 파이프라인 최신 프레임을 VideoStreamTrack으로 감싸 송출한다.
시그널링은 WHIP(IETF 표준 — SDP를 application/sdp로 POST, answer SDP 수신):
comms.webrtc_signal_url = 미디어 서버(MediaMTX)의 WHIP 엔드포인트
(예: http://<관제PC>:8889/tarc/whip — ../../media_server/README.md 참고).

⚠실기 미검증 + aiortc 선택 의존 — 미설치면 start_stream()이 경고만 남기고
무시된다 (CQB 조종·SLAM은 영상 없이도 동작해야 한다 — 기능 격리).
"""
import asyncio
import threading
import time
import urllib.request

from src.utils.logger import get_logger

logger = get_logger("comms")


class VideoStreamer:
    """CQB WebRTC 송출기 — start_stream / stop_stream (기획서 6.3)."""

    def __init__(self, config, frame_provider):
        comms_cfg = config["comms"]
        self._signal_url = config["comms"]["webrtc_signal_url"]
        self._retry_sec = comms_cfg.get("webrtc_retry_sec", 3.0)
        self._max_retry_sec = comms_cfg.get("webrtc_max_retry_sec", 30.0)
        self._frame_provider = frame_provider   # fn() -> BGR ndarray | None
        self._thread = None
        self._loop = None
        self._pc = None
        self._stop_event = threading.Event()
        self.is_streaming = False
        self.connection_status = "disconnected"
        self.last_connected_at = None
        self.reconnect_count = 0
        self.last_error = None

    def start_stream(self):
        if self.is_streaming:
            return True
        try:
            import aiortc  # noqa: F401 — 설치 확인만
        except ImportError:
            self.connection_status = "unavailable"
            self.last_error = "aiortc 미설치"
            logger.warning("aiortc 미설치 — WebRTC 송출 생략 (CQB 조종은 계속 동작. "
                           "pip install aiortc 후 재기동)")
            return False
        self._stop_event.clear()
        self.is_streaming = True
        self.connection_status = "connecting"
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info("WebRTC 송출 시작 — 시그널링 %s", self._signal_url)
        return True

    def stop_stream(self):
        self.is_streaming = False
        self.connection_status = "stopped"
        self._stop_event.set()
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None
        logger.info("WebRTC 송출 종료")

    # ---------- 내부: asyncio 스레드 ----------

    def _run_loop(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        retry_sec = self._retry_sec
        try:
            while self.is_streaming:
                try:
                    self.reconnect_count += 1
                    self._loop.run_until_complete(self._connect())
                    self.connection_status = "connected"
                    self.last_connected_at = time.time()
                    self.last_error = None
                    if self.is_streaming:
                        self._loop.run_forever()
                except Exception as exc:
                    self.last_error = str(exc)
                    self.connection_status = "reconnecting"
                    logger.warning("WebRTC 연결/송출 실패: %s", exc)
                finally:
                    if self._pc is not None:
                        self._loop.run_until_complete(self._pc.close())
                        self._pc = None

                if self.is_streaming:
                    logger.warning("WebRTC %.1f초 후 재접속", retry_sec)
                    self._stop_event.wait(retry_sec)
                    retry_sec = min(retry_sec * 2, self._max_retry_sec)
        finally:
            self._loop.close()
            self._loop = None
            self.is_streaming = False
            if self.connection_status != "stopped":
                self.connection_status = "disconnected"

    async def _connect(self):
        from aiortc import RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
        from av import VideoFrame

        frame_provider = self._frame_provider

        class PipelineVideoTrack(VideoStreamTrack):
            """파이프라인 최신 프레임을 WebRTC 트랙으로 — 프레임 없으면 직전 유지."""

            def __init__(self):
                super().__init__()
                self._last = None

            async def recv(self):
                pts, time_base = await self.next_timestamp()
                bgr = frame_provider()
                if bgr is not None:
                    self._last = bgr
                if self._last is None:
                    await asyncio.sleep(0.05)
                    return await self.recv()
                frame = VideoFrame.from_ndarray(self._last, format="bgr24")
                frame.pts = pts
                frame.time_base = time_base
                return frame

        self._pc = RTCPeerConnection()

        @self._pc.on("connectionstatechange")
        async def _on_connection_state_change():
            state = self._pc.connectionState
            if state in ("failed", "disconnected", "closed"):
                logger.warning("WebRTC 연결 상태 변경: %s", state)
                self._loop.call_soon_threadsafe(self._loop.stop)

        self._pc.addTrack(PipelineVideoTrack())
        offer = await self._pc.createOffer()
        await self._pc.setLocalDescription(offer)

        # WHIP 시그널링 (IETF 표준) — MediaMTX 등 표준 미디어 서버와 호환
        payload = self._pc.localDescription.sdp.encode("utf-8")
        request = urllib.request.Request(
            self._signal_url, data=payload,
            headers={"Content-Type": "application/sdp"})
        with urllib.request.urlopen(request, timeout=5.0) as response:
            answer_sdp = response.read().decode("utf-8")
        await self._pc.setRemoteDescription(
            RTCSessionDescription(sdp=answer_sdp, type="answer"))
        logger.info("WebRTC 연결 수립 (목표 종단간 지연 500ms 이하 — Phase 3 실측)")
