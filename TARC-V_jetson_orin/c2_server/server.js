// TARC-V c2_server — REST API + WebSocket 브릿지 + DB 영속화 (기획서 2.1·8장)
//
// 채널 구성 (기획서 8.2):
//   REST  GET  /api/robots            전체 로봇 현재 상태
//         POST /api/missions/start    작전 시작 (PATROL|CQB) → 로봇에 WS 하달
//         GET  /api/alerts?limit=10   최근 경보
//         POST /internal/alerts       vision_server → 경보 수신 (서버 간 — 🔷)
//   WS    /telemetry   로봇→관제 (수신 후 대시보드 청취자에게 중계 + DB 갱신)
//         /cmd_vel     관제→로봇 (조이스틱 중계)
// 역할 구분은 같은 경로에 붙은 클라이언트 전원에게 "자기 것 빼고" 중계하는
// 브로드캐스트로 처리한다 — MVP 단순화 (로봇 1대 · 통제관 1석 전제, 11장 ⑦).
"use strict";
const fs = require("fs");
const http = require("http");
const path = require("path");
const crypto = require("crypto");
const express = require("express");
const { WebSocketServer } = require("ws");
const { open, createStore } = require("./src/db");
const notifier = require("./src/notifier");

const PORT = process.env.PORT || 8000;
const LOCAL_BASE = `http://127.0.0.1:${PORT}`;   // 온보드 스냅샷(상대 URL) 수신용
const SNAPSHOT_DIR = path.join(__dirname, "snapshots");
fs.mkdirSync(SNAPSHOT_DIR, { recursive: true });

const db = open();
const store = createStore(db);
const app = express();
const cmdRobots = new Map();       // robot_id(string) -> UGV command WebSocket
const pendingMissionAcks = new Map();
const MISSION_ACK_TIMEOUT_MS = Number(process.env.MISSION_ACK_TIMEOUT_MS || 12000);
app.use(express.json({ limit: "10mb" }));   // 온보드 경보 스냅샷(base64) 수용
app.use("/snapshots", express.static(SNAPSHOT_DIR));   // image_url 제공 (기획서 7.1)

// ---------- REST (기획서 8.1 그대로) ----------

app.get("/api/robots", (req, res) => {
  res.json(store.listRobots.all());
});

app.post("/api/missions/start", async (req, res) => {
  const { robot_id, type, map_id } = req.body || {};
  if (!robot_id || !["PATROL", "CQB"].includes(type)) {
    return res.status(400).json({ error: "robot_id·type(PATROL|CQB) 필수" });
  }
  // PATROL은 저장된 경로가 전제 — 빈 웨이포인트로 시작하면 로봇이 "순찰 중"
  // 상태로 제자리에 머무는 반쪽 임무가 된다. 임무 기록(INSERT) 전에 거부한다
  // (2026-08-18 가드 — 팀 검토 반영)
  const waypoints = map_id
    ? store.waypointsByMap.all(map_id).map(w => [w.sequence_order, w.coord_x, w.coord_y])
    : [];
  if (type === "PATROL" && waypoints.length === 0) {
    return res.status(400).json({
      error: `PATROL 시작 불가 — map_id(${map_id || "미지정"})에 저장된 웨이포인트가 없다. `
        + "POST /api/waypoints 로 경로를 먼저 저장하라",
    });
  }
  const robotSocket = cmdRobots.get(String(robot_id));
  if (!robotSocket || robotSocket.readyState !== 1) {
    return res.status(503).json({
      error: `로봇 ${robot_id} command WebSocket 미연결 — UGV 엔진 연결 후 재시도`,
    });
  }
  const start_time = new Date().toISOString();
  const info = store.startMission.run({ robot_id, type, start_time });
  const mission_id = info.lastInsertRowid;
  const request_id = crypto.randomUUID();
  try {
    const ackPromise = new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        pendingMissionAcks.delete(request_id);
        reject(new Error("UGV mission ACK 시간 초과"));
      }, MISSION_ACK_TIMEOUT_MS);
      pendingMissionAcks.set(request_id, {
        robot_id: String(robot_id),
        resolve: (ack) => { clearTimeout(timer); resolve(ack); },
      });
    });
    try {
      robotSocket.send(JSON.stringify({
        type: "mission_start", request_id, mission_type: type,
        mission_id, map_id, waypoints,
      }));
    } catch (sendError) {
      const pending = pendingMissionAcks.get(request_id);
      pendingMissionAcks.delete(request_id);
      pending?.resolve({ ok: false, error: `UGV 명령 전송 실패: ${sendError.message}` });
    }
    const ack = await ackPromise;
    if (!ack.ok) throw new Error(ack.error || "UGV가 임무 시작을 거부함");
    res.json({ mission_id, start_time, status: ack.status, acknowledged: true });
  } catch (err) {
    pendingMissionAcks.delete(request_id);
    store.endMission.run({ mission_id, end_time: new Date().toISOString() });
    res.status(409).json({ error: `임무 시작 실패 — ${err.message}`, mission_id });
  }
});

// 순찰 경로 저장·조회 API (2026-08-18 신설 — 팀 검토 반영: 기존에는 저장 수단이
// DB 직접 INSERT뿐이라 C2에서 경로를 저장할 방법이 사실상 없었다)
app.post("/api/waypoints", (req, res) => {
  const { map_id, waypoints } = req.body || {};
  if (!map_id || !Array.isArray(waypoints) || waypoints.length === 0) {
    return res.status(400).json({ error: "map_id·waypoints[](1개 이상) 필수" });
  }
  for (let i = 0; i < waypoints.length; i++) {
    const w = waypoints[i] || {};
    if (typeof w.coord_x !== "number" || typeof w.coord_y !== "number") {
      return res.status(400).json({ error: `waypoints[${i}]: coord_x·coord_y 숫자 필수` });
    }
  }
  store.replaceRoute(map_id, waypoints);   // 같은 map_id 기존 경로 교체 (기획서 7.1)
  res.json({ map_id, count: waypoints.length });
});

app.get("/api/waypoints", (req, res) => {
  if (!req.query.map_id) return res.status(400).json({ error: "map_id 필수" });
  res.json(store.waypointsByMap.all(req.query.map_id));
});

app.get("/api/alerts", (req, res) => {
  const limit = Math.min(parseInt(req.query.limit || "10", 10), 100);
  res.json(store.recentAlerts.all(limit));
});

// vision_server(관제측 추론)가 경보를 넘기는 내부 경로 (🔷 기획서 8장 미정의분)
app.post("/internal/alerts", (req, res) => {
  const { robot_id, threat_type, image_url, timestamp } = req.body || {};
  if (!robot_id || !threat_type || !image_url) {
    return res.status(400).json({ error: "robot_id·threat_type·image_url 필수" });
  }
  const info = store.insertAlert.run({
    robot_id, threat_type, image_url,
    timestamp: timestamp || new Date().toISOString(),
  });
  // 대시보드 인디케이터·팝업용 실시간 통지 (기획서 9장 — 최종 판단은 통제관)
  broadcast(telemetryClients, null, JSON.stringify({
    type: "alert", alert_id: info.lastInsertRowid, robot_id, threat_type, image_url,
  }));
  notifier.sendAlert({ robot_id, threat_type, image_url, timestamp }, LOCAL_BASE);
  res.json({ alert_id: info.lastInsertRowid });
});

// ---------- WebSocket 브릿지 (기획서 8.2) ----------

const server = http.createServer(app);
const telemetryClients = new Set();
const cmdClients = new Set();

function broadcast(clients, sender, data) {
  for (const client of clients) {
    if (client !== sender && client.readyState === 1) client.send(data);
  }
}

function saveSnapshotB64(b64, robotId) {
  // 온보드 경보의 base64 스냅샷 → 파일 저장 → image_url 생성 (증거 보존 원칙 유지)
  const name = `onboard_${robotId}_${Date.now()}.jpg`;
  fs.writeFileSync(path.join(SNAPSHOT_DIR, name), Buffer.from(b64, "base64"));
  return `/snapshots/${name}`;
}

const wss = new WebSocketServer({ server });
wss.on("connection", (ws, req) => {
  const channel = (req.url || "").split("?")[0];
  if (channel === "/telemetry") {
    telemetryClients.add(ws);
    ws.on("close", () => telemetryClients.delete(ws));
    ws.on("message", (raw) => {
      broadcast(telemetryClients, ws, raw.toString());   // 대시보드 중계
      try {
        const msg = JSON.parse(raw.toString());
        if (msg.type === "telemetry") {
          store.updateRobot.run({
            robot_id: msg.robot_id, status: msg.status,
            battery_level: msg.battery_level, x: msg.x, y: msg.y,
          });
        } else if (msg.type === "alert") {   // 온보드 추론 경보 (config_onboard판)
          const image_url = msg.snapshot_b64
            ? saveSnapshotB64(msg.snapshot_b64, msg.robot_id) : "(스냅샷 없음)";
          store.insertAlert.run({
            robot_id: msg.robot_id, threat_type: msg.threat_type,
            image_url, timestamp: msg.ts || new Date().toISOString(),
          });
          broadcast(telemetryClients, ws, JSON.stringify({
            type: "alert", robot_id: msg.robot_id,
            threat_type: msg.threat_type, image_url,
          }));
          notifier.sendAlert({ robot_id: msg.robot_id, threat_type: msg.threat_type,
                               image_url, timestamp: msg.ts }, LOCAL_BASE);
        }
      } catch { /* 형식 오류 — 중계만 하고 저장 생략 */ }
    });
  } else if (channel === "/cmd_vel") {
    cmdClients.add(ws);
    const requestUrl = new URL(req.url, LOCAL_BASE);
    const role = requestUrl.searchParams.get("role");
    const robotId = requestUrl.searchParams.get("robot_id");
    if (role === "ugv" && robotId) {
      cmdRobots.set(robotId, ws);
      console.log(`[INFO] UGV command 연결: robot_id=${robotId}`);
    }
    ws.on("close", () => {
      cmdClients.delete(ws);
      if (robotId && cmdRobots.get(robotId) === ws) {
        cmdRobots.delete(robotId);
        console.warn(`[WARN] UGV command 연결 종료: robot_id=${robotId}`);
      }
    });
    ws.on("message", (raw) => {
      const text = raw.toString();
      try {
        const msg = JSON.parse(text);
        if (msg.type === "mission_ack" && msg.request_id) {
          const pending = pendingMissionAcks.get(msg.request_id);
          if (role === "ugv" && robotId && cmdRobots.get(robotId) === ws
              && pending && pending.robot_id === robotId
              && robotId === String(msg.robot_id)) {
            pendingMissionAcks.delete(msg.request_id);
            pending.resolve(msg);
          }
          return;
        }
      } catch { /* 일반 cmd_vel 메시지는 아래에서 그대로 중계 */ }
      broadcast(cmdClients, ws, text);
    });
  } else {
    ws.close(1008, "지원 채널: /telemetry /cmd_vel");
  }
});

server.listen(PORT, () => {
  console.log(`[INFO] c2_server 기동: http://0.0.0.0:${PORT}  (WS: /telemetry /cmd_vel)`);
  console.log(notifier.isEnabled
    ? "[INFO] 텔레그램 경보 알림 활성"
    : "[INFO] 텔레그램 알림 비활성 — TELEGRAM_BOT_TOKEN·TELEGRAM_CHAT_ID 설정 시 활성 (README)");
});
