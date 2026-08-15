// MAP VIEWER — SLAM 지도·순찰 경로·기체 위치 (기획서 9장)
// TODO(Phase 2): ROS3DJS + rosbridge로 /map·/plan 시각화. 골격 단계는
// 텔레메트리 좌표만 단순 캔버스에 점으로 찍는다 (지도 없이도 이동 확인 가능).
import React, { useEffect, useRef } from "react";

const SCALE_PX_PER_M = 40;

export default function MapViewer({ telemetry }) {
  const canvasRef = useRef(null);
  const trailRef = useRef([]);

  useEffect(() => {
    if (!telemetry || telemetry.x == null) return;
    trailRef.current.push([telemetry.x, telemetry.y]);
    if (trailRef.current.length > 500) trailRef.current.shift();

    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#0d1220";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    const cx = canvas.width / 2, cy = canvas.height / 2;

    ctx.strokeStyle = "#3d5afe";
    ctx.beginPath();
    trailRef.current.forEach(([x, y], i) => {
      const px = cx + x * SCALE_PX_PER_M, py = cy - y * SCALE_PX_PER_M;
      i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
    });
    ctx.stroke();

    const px = cx + telemetry.x * SCALE_PX_PER_M;
    const py = cy - telemetry.y * SCALE_PX_PER_M;
    ctx.fillStyle = "#00e676";
    ctx.beginPath();
    ctx.arc(px, py, 6, 0, Math.PI * 2);
    ctx.fill();
    if (telemetry.yaw != null) {
      ctx.strokeStyle = "#00e676";
      ctx.beginPath();
      ctx.moveTo(px, py);
      ctx.lineTo(px + 14 * Math.cos(telemetry.yaw), py - 14 * Math.sin(telemetry.yaw));
      ctx.stroke();
    }
  }, [telemetry]);

  return (
    <div>
      <h3 style={{ marginTop: 0 }}>MAP VIEWER</h3>
      <canvas ref={canvasRef} width={520} height={300}
              style={{ width: "100%", border: "1px solid #223" }} />
      <small>골격: odom 궤적만 표시 — ROS3DJS 지도 연동은 Phase 2 (docs 참고)</small>
    </div>
  );
}
