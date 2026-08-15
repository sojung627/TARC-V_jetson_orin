// JOYSTICK — CQB 텔레옵 (기획서 9장 · CQB 진입 시에만 활성화)
// 유지 송신: 버튼을 누르는 동안 10Hz로 cmd_vel 연속 전송 — 엔진 데드맨(0.5초)의
// 근거가 되는 연속 스트림이다 (기획서 8.3). 떼면 즉시 0을 보낸다.
import React, { useEffect, useRef } from "react";

const SEND_HZ = 10;
const LINEAR_MPS = 0.3;
const ANGULAR_RPS = 0.8;

export default function Joystick({ enabled }) {
  const wsRef = useRef(null);
  const velRef = useRef({ linear_x: 0, angular_z: 0 });
  const timerRef = useRef(null);

  useEffect(() => {
    if (!enabled) return undefined;
    const ws = new WebSocket(`ws://${location.host}/cmd_vel`);
    wsRef.current = ws;
    timerRef.current = setInterval(() => {
      if (ws.readyState === 1) {
        ws.send(JSON.stringify({ type: "cmd_vel", ...velRef.current,
                                 ts: new Date().toISOString() }));
      }
    }, 1000 / SEND_HZ);
    return () => { clearInterval(timerRef.current); ws.close(); };
  }, [enabled]);

  const hold = (linear_x, angular_z) => () => { velRef.current = { linear_x, angular_z }; };
  const release = () => { velRef.current = { linear_x: 0, angular_z: 0 }; };

  const btn = { width: 64, height: 48, fontSize: 20, opacity: enabled ? 1 : 0.3 };

  return (
    <div>
      <h3 style={{ marginTop: 0 }}>JOYSTICK {enabled ? "" : "(CQB 진입 시 활성화)"}</h3>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 64px)",
                    gap: 6, justifyContent: "center" }}>
        <span />
        <button style={btn} disabled={!enabled}
                onMouseDown={hold(LINEAR_MPS, 0)} onMouseUp={release}
                onMouseLeave={release} onTouchStart={hold(LINEAR_MPS, 0)}
                onTouchEnd={release}>▲</button>
        <span />
        <button style={btn} disabled={!enabled}
                onMouseDown={hold(0, ANGULAR_RPS)} onMouseUp={release}
                onMouseLeave={release} onTouchStart={hold(0, ANGULAR_RPS)}
                onTouchEnd={release}>◀</button>
        <button style={btn} disabled={!enabled}
                onMouseDown={hold(-LINEAR_MPS, 0)} onMouseUp={release}
                onMouseLeave={release} onTouchStart={hold(-LINEAR_MPS, 0)}
                onTouchEnd={release}>▼</button>
        <button style={btn} disabled={!enabled}
                onMouseDown={hold(0, -ANGULAR_RPS)} onMouseUp={release}
                onMouseLeave={release} onTouchStart={hold(0, -ANGULAR_RPS)}
                onTouchEnd={release}>▶</button>
      </div>
      <small>버튼 유지 = 10Hz 연속 송신 · 떼면 정지 — 데드맨 근거 스트림 (기획서 8.3)</small>
    </div>
  );
}
