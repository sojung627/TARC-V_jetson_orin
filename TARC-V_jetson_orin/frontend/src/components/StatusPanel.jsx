// STATUS — 배터리·모드 표시 + 최근 경보 목록 (기획서 9장)
import React from "react";

export default function StatusPanel({ telemetry, alerts }) {
  return (
    <div>
      <h3 style={{ marginTop: 0 }}>STATUS</h3>
      {telemetry ? (
        <ul style={{ lineHeight: 1.9 }}>
          <li>모드: <b>{telemetry.status}</b></li>
          <li>배터리: <b>{telemetry.battery_level}%</b></li>
          <li>위치: ({telemetry.x?.toFixed?.(2) ?? "—"}, {telemetry.y?.toFixed?.(2) ?? "—"})</li>
        </ul>
      ) : (
        <p style={{ color: "#8892aa" }}>텔레메트리 대기 중… (로봇 미접속)</p>
      )}
      <h4>최근 경보 (GET /api/alerts)</h4>
      <ul>
        {alerts.map(a => (
          <li key={a.alert_id}>
            [{a.timestamp?.slice(11, 19)}] {a.threat_type}{" "}
            {a.image_url && !a.image_url.startsWith("(") && (
              <a href={a.image_url} target="_blank" rel="noreferrer"
                 style={{ color: "#7fa8ff" }}>스냅샷</a>
            )}
          </li>
        ))}
        {alerts.length === 0 && <li style={{ color: "#8892aa" }}>없음</li>}
      </ul>
    </div>
  );
}
