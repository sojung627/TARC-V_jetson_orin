// TARC-V C2 대시보드 — 한 화면 통제 원칙 (기획서 9장: 화면 전환을 만들지 않는다)
// 골격 단계: MAP VIEWER(ROS3DJS)·LIVE VIEW(WebRTC)는 Phase 2·3 연동 시 채운다.
// ※Tailwind는 기획서 확정 스택이나 골격 단계는 인라인 스타일 — 도입 시 교체.
import React, { useEffect, useState, useRef } from "react";
import MapViewer from "./components/MapViewer.jsx";
import LiveView from "./components/LiveView.jsx";
import StatusPanel from "./components/StatusPanel.jsx";
import Joystick from "./components/Joystick.jsx"; 

const panel = {
  border: "1px solid #334", borderRadius: 8, padding: 12,
  background: "#0d1220", color: "#dde3f0", minHeight: 260,
};

function playAlertTone() {
  try {
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext) return;
    const context = new AudioContext();
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    oscillator.frequency.value = 880;
    gain.gain.setValueAtTime(0.15, context.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, context.currentTime + 0.35);
    oscillator.connect(gain).connect(context.destination);
    oscillator.start();
    oscillator.stop(context.currentTime + 0.35);
    oscillator.onended = () => context.close();
  } catch { /* 브라우저 자동재생 정책상 실패해도 시각 경보는 유지 */ }
}

export default function App() {
  const [telemetry, setTelemetry] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [banner, setBanner] = useState(null);   // 경보 인디케이터 (기획서 9장)
  const [missionMessage, setMissionMessage] = useState("");
  const [isStarting, setIsStarting] = useState(false);
  const wsRef = useRef(null);

  useEffect(() => {
    // 텔레메트리 구독 — c2_server WS 브릿지 (기획서 8.2)
    const ws = new WebSocket(`ws://${location.host}/telemetry`);
    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === "telemetry") setTelemetry(msg);
        if (msg.type === "alert") {
          setBanner(msg);                       // 상단 인디케이터 + 팝업 동시 (9장)
          playAlertTone();                      // 브라우저 경고음 — GPIO 가정 없음
          fetch("/api/alerts?limit=10").then(r => r.json()).then(setAlerts);
        }
      } catch { /* 무시 */ }
    };
    wsRef.current = ws;
    fetch("/api/alerts?limit=10").then(r => r.json()).then(setAlerts).catch(() => {});
    return () => ws.close();
  }, []);

  const startMission = async (type) => {
    const map_id = type === "PATROL"
      ? (prompt("map_id (Waypoints가 등록된 지도)", "base_A") || undefined)
      : undefined;
    if (type === "PATROL" && !map_id) {
      setMissionMessage("PATROL을 시작하려면 map_id가 필요합니다.");
      return;
    }
    setMissionMessage("");
    setIsStarting(true);
    try {
      const response = await fetch("/api/missions/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ robot_id: 1, type, map_id }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "임무 시작에 실패했습니다.");
      setMissionMessage(`${type} 임무가 UGV에서 승인되었습니다. (mission_id: ${data.mission_id})`);
    } catch (error) {
      setMissionMessage(error.message);
    } finally {
      setIsStarting(false);
    }
  };

  const isCqb = telemetry?.status === "CQB";
  const isVideoActive = isCqb || telemetry?.status === "PATROL";

  return (
    <div style={{ fontFamily: "sans-serif", background: "#070a12", minHeight: "100vh", padding: 16 }}>
      {banner && (
        <div style={{ background: "#7a1020", color: "#fff", padding: "10px 16px",
                      borderRadius: 8, marginBottom: 12, display: "flex",
                      justifyContent: "space-between", alignItems: "center" }}>
          <b>⚠ 경보: {banner.threat_type} 탐지 — 최종 판단은 통제관이 내린다</b>
          <span>
            {banner.image_url && !banner.image_url.startsWith("(") && (
              <a href={banner.image_url} target="_blank" rel="noreferrer"
                 style={{ color: "#ffd0d0", marginRight: 16 }}>스냅샷 확인</a>
            )}
            <button onClick={() => setBanner(null)}>확인</button>
          </span>
        </div>
      )}

      <div style={{ display: "flex", gap: 12, marginBottom: 12, alignItems: "center" }}>
        <h2 style={{ color: "#e8edf8", margin: 0 }}>TARC-V C2</h2>
        <button disabled={isStarting} onClick={() => startMission("PATROL")}>PATROL 시작</button>
        <button disabled={isStarting} onClick={() => startMission("CQB")}>CQB 시작</button>
        {missionMessage && <small style={{ color: "#ffd166" }}>{missionMessage}</small>}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr", gap: 12 }}>
        <div style={panel}><MapViewer telemetry={telemetry} /></div>
        <div style={panel}><LiveView active={isVideoActive} /></div>
        <div style={panel}><StatusPanel telemetry={telemetry} alerts={alerts} /></div>
        <div style={panel}>
          {/* JOYSTICK — CQB 진입 시에만 활성 (기획서 9장) */}
          <Joystick enabled={isCqb} />
        </div>
      </div>
    </div>
  );
}
