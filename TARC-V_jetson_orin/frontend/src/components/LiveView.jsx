// LIVE VIEW — WebRTC 카메라 실시간 영상 (기획서 9장, 목표 지연 ≤500ms)
// WHEP(IETF 표준)으로 media_server(MediaMTX :8889)의 tarc 스트림을 받는다.
// CQB 진입 시에만 연결 — 스트림 개시는 엔진 video_streamer(WHIP 송출)가 한다.
import React, { useEffect, useRef, useState } from "react";

const MEDIA_PORT = 8889;
const STREAM = "tarc";

export default function LiveView({ active }) {
  const videoRef = useRef(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!active) return undefined;
    setError(null);
    const pc = new RTCPeerConnection();
    pc.addTransceiver("video", { direction: "recvonly" });
    pc.ontrack = (e) => {
      if (videoRef.current) videoRef.current.srcObject = e.streams[0];
    };
    let cancelled = false;
    (async () => {
      try {
        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        const res = await fetch(
          `http://${location.hostname}:${MEDIA_PORT}/${STREAM}/whep`, {
            method: "POST",
            headers: { "Content-Type": "application/sdp" },
            body: pc.localDescription.sdp,
          });
        if (!res.ok) throw new Error(`WHEP ${res.status} — 송출(로봇 CQB)·미디어 서버 확인`);
        const answer = await res.text();
        if (!cancelled) await pc.setRemoteDescription({ type: "answer", sdp: answer });
      } catch (err) {
        if (!cancelled) setError(String(err.message || err));
      }
    })();
    return () => { cancelled = true; pc.close(); };
  }, [active]);

  return (
    <div>
      <h3 style={{ marginTop: 0 }}>LIVE VIEW</h3>
      {active ? (
        <>
          <video ref={videoRef} autoPlay playsInline muted
                 style={{ width: "100%", maxHeight: 240, background: "#000" }} />
          {error && <small style={{ color: "#ff8a8a" }}>{error} — media_server/README.md 참고</small>}
        </>
      ) : (
        <div style={{ height: 240, display: "flex", alignItems: "center",
                      justifyContent: "center", border: "1px dashed #345",
                      color: "#8892aa" }}>
          대기 — CQB 진입 시 스트림 개시 (기획서 4.3)
        </div>
      )}
    </div>
  );
}
