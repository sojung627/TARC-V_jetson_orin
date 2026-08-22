// MAP VIEWER — SLAM 지도·순찰 경로·기체 위치 (기획서 9장)
// TODO(Phase 2): ROS3DJS + rosbridge로 /map·/plan 시각화. 골격 단계는
// 텔레메트리 좌표만 단순 캔버스에 점으로 찍는다 (지도 없이도 이동 확인 가능).
import React, { useEffect, useRef, useState } from "react";

export default function MapViewer({ telemetry }) {
  const canvasRef = useRef(null);
  const trailRef = useRef([]);
  const [mapId, setMapId] = useState("base_A");
  const [waypoints, setWaypoints] = useState([]);
  const [message, setMessage] = useState("");

  const CANVAS_WIDTH = 520;
  const CANVAS_HEIGHT = 300;
  const SCALE_PX_PER_M = 40;

  useEffect(() => {
    if (!telemetry || telemetry.x == null || telemetry.y == null) return;
    trailRef.current.push([telemetry.x, telemetry.y]);
    if (trailRef.current.length > 500) trailRef.current.shift();
  }, [telemetry]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const centerX = CANVAS_WIDTH / 2;
    const centerY = CANVAS_HEIGHT / 2;
    const toCanvas = (x, y) => [
      centerX + x * SCALE_PX_PER_M,
      centerY - y * SCALE_PX_PER_M,
    ];

    ctx.fillStyle = "#0d1220";
    ctx.fillRect(0, 0, CANVAS_WIDTH, CANVAS_HEIGHT);

    // 임시 좌표 격자: 실제 ROS /map 연결 전에도 미터 단위 위치를 읽을 수 있다.
    ctx.strokeStyle = "#1d2940";
    ctx.lineWidth = 1;
    for (let x = centerX % SCALE_PX_PER_M; x < CANVAS_WIDTH; x += SCALE_PX_PER_M) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, CANVAS_HEIGHT);
      ctx.stroke();
    }
    for (let y = centerY % SCALE_PX_PER_M; y < CANVAS_HEIGHT; y += SCALE_PX_PER_M) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(CANVAS_WIDTH, y);
      ctx.stroke();
    }

    ctx.strokeStyle = "#53627d";
    ctx.beginPath();
    ctx.moveTo(centerX, 0);
    ctx.lineTo(centerX, CANVAS_HEIGHT);
    ctx.moveTo(0, centerY);
    ctx.lineTo(CANVAS_WIDTH, centerY);
    ctx.stroke();

    if (trailRef.current.length > 1) {
      ctx.strokeStyle = "#3d5afe";
      ctx.lineWidth = 2;
      ctx.beginPath();
      trailRef.current.forEach(([x, y], index) => {
        const [canvasX, canvasY] = toCanvas(x, y);
        if (index === 0) ctx.moveTo(canvasX, canvasY);
        else ctx.lineTo(canvasX, canvasY);
      });
      ctx.stroke();
    }

    waypoints.forEach((waypoint, index) => {
      const [canvasX, canvasY] = toCanvas(waypoint.coord_x, waypoint.coord_y);
      ctx.fillStyle = "#ffb300";
      ctx.beginPath();
      ctx.arc(canvasX, canvasY, 7, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#111827";
      ctx.font = "bold 10px sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(String(index + 1), canvasX, canvasY);
    });

    if (telemetry?.x != null && telemetry?.y != null) {
      const [canvasX, canvasY] = toCanvas(telemetry.x, telemetry.y);
      ctx.fillStyle = "#00e676";
      ctx.beginPath();
      ctx.arc(canvasX, canvasY, 6, 0, Math.PI * 2);
      ctx.fill();
      if (telemetry.yaw != null) {
        ctx.strokeStyle = "#00e676";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(canvasX, canvasY);
        ctx.lineTo(
          canvasX + 16 * Math.cos(telemetry.yaw),
          canvasY - 16 * Math.sin(telemetry.yaw),
        );
        ctx.stroke();
      }
    }
  }, [telemetry, waypoints]);

  const addWaypoint = (event) => {
    const canvas = canvasRef.current;
    const rect = canvas.getBoundingClientRect();
    const canvasX = (event.clientX - rect.left) * (CANVAS_WIDTH / rect.width);
    const canvasY = (event.clientY - rect.top) * (CANVAS_HEIGHT / rect.height);
    const coord_x = Number(((canvasX - CANVAS_WIDTH / 2) / SCALE_PX_PER_M).toFixed(2));
    const coord_y = Number(((CANVAS_HEIGHT / 2 - canvasY) / SCALE_PX_PER_M).toFixed(2));
    setWaypoints((current) => [...current, { coord_x, coord_y }]);
    setMessage(`웨이포인트 ${waypoints.length + 1} 추가: (${coord_x}, ${coord_y})`);
  };

  const loadWaypoints = async () => {
    if (!mapId.trim()) {
      setMessage("map_id를 입력하세요.");
      return;
    }
    try {
      const response = await fetch(`/api/waypoints?map_id=${encodeURIComponent(mapId.trim())}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "웨이포인트를 불러오지 못했습니다.");
      setWaypoints(data.map(({ coord_x, coord_y }) => ({ coord_x, coord_y })));
      setMessage(`${data.length}개의 웨이포인트를 불러왔습니다.`);
    } catch (error) {
      setMessage(error.message);
    }
  };

  const saveWaypoints = async () => {
    if (!mapId.trim() || waypoints.length === 0) {
      setMessage("map_id와 웨이포인트를 먼저 입력하세요.");
      return;
    }
    try {
      const response = await fetch("/api/waypoints", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ map_id: mapId.trim(), waypoints }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "웨이포인트를 저장하지 못했습니다.");
      setMessage(`${data.count}개의 웨이포인트를 저장했습니다.`);
    } catch (error) {
      setMessage(error.message);
    }
  };

  const removeLastWaypoint = () => {
    setWaypoints((current) => current.slice(0, -1));
    setMessage("마지막 웨이포인트를 삭제했습니다.");
  };

  const clearWaypoints = () => {
    setWaypoints([]);
    setMessage("웨이포인트를 모두 삭제했습니다.");
  };

  return (
    <div>
      <h3 style={{ marginTop: 0 }}>MAP VIEWER</h3>
      <canvas
        ref={canvasRef}
        width={CANVAS_WIDTH}
        height={CANVAS_HEIGHT}
        onClick={addWaypoint}
        style={{ width: "100%", border: "1px solid #223", cursor: "crosshair" }}
      />
      <div style={{ display: "flex", gap: 6, marginTop: 8, flexWrap: "wrap" }}>
        <input
          value={mapId}
          onChange={(event) => setMapId(event.target.value)}
          placeholder="map_id"
          aria-label="map_id"
          style={{ width: 90 }}
        />
        <button onClick={loadWaypoints}>경로 불러오기</button>
        <button onClick={saveWaypoints}>경로 저장</button>
        <button onClick={removeLastWaypoint} disabled={waypoints.length === 0}>마지막 삭제</button>
        <button onClick={clearWaypoints} disabled={waypoints.length === 0}>전체 삭제</button>
      </div>
      <small style={{ display: "block", marginTop: 6, color: "#aab4c8" }}>
        웨이포인트 {waypoints.length}개 · {message || "지도를 클릭해 순찰 경로를 추가하세요."}
      </small>
    </div>
  );
}
