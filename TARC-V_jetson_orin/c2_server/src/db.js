// DB 영속화 — SQLite (기획서 7장 · 상태와 이력의 분리 원칙)
//   Robots: 현재 값만 갱신 / Missions·Alerts: 추가만, 삭제 없음
"use strict";
const fs = require("fs");
const path = require("path");
const Database = require("better-sqlite3");

const DB_PATH = process.env.TARCV_DB_PATH
  ? path.resolve(process.env.TARCV_DB_PATH)
  : path.join(__dirname, "..", "tarc_v.db");
const SCHEMA_PATH = path.join(__dirname, "..", "schema.sql");

function open() {
  const db = new Database(DB_PATH);
  db.pragma("journal_mode = WAL");
  db.exec(fs.readFileSync(SCHEMA_PATH, "utf-8"));
  // MVP 기본 로봇 1대 등록 (기획서 11장 ⑦ — 다기체는 robot_id로 확장)
  db.prepare("INSERT OR IGNORE INTO Robots (robot_id, status) VALUES (1, 'IDLE')").run();
  return db;
}

function createStore(db) {
  const store = {
    // --- Robots: 현재 상태만 갱신 ---
    updateRobot: db.prepare(
      `UPDATE Robots SET status=@status, battery_level=@battery_level,
       current_x=@x, current_y=@y WHERE robot_id=@robot_id`),
    listRobots: db.prepare(
      "SELECT robot_id, status, battery_level, current_x, current_y FROM Robots"),

    // --- Missions: 이력 추가 전용 ---
    startMission: db.prepare(
      `INSERT INTO Missions (robot_id, type, start_time)
       VALUES (@robot_id, @type, @start_time)`),
    endMission: db.prepare(
      "UPDATE Missions SET end_time=@end_time WHERE mission_id=@mission_id"),

    // --- Alerts: 증거 보존 — image_url 필수 ---
    insertAlert: db.prepare(
      `INSERT INTO Alerts (robot_id, threat_type, image_url, timestamp)
       VALUES (@robot_id, @threat_type, @image_url, @timestamp)`),
    recentAlerts: db.prepare(
      `SELECT alert_id, threat_type, image_url, timestamp FROM Alerts
       ORDER BY timestamp DESC LIMIT ?`),

    // --- Waypoints: 순찰 경로 (map_id 종속 — 기획서 7.1) ---
    waypointsByMap: db.prepare(
      `SELECT waypoint_id, map_id, coord_x, coord_y, sequence_order
       FROM Waypoints WHERE map_id=? ORDER BY sequence_order`),
    insertWaypoint: db.prepare(
      `INSERT INTO Waypoints (map_id, coord_x, coord_y, sequence_order)
       VALUES (@map_id, @coord_x, @coord_y, @sequence_order)`),
    deleteWaypointsByMap: db.prepare("DELETE FROM Waypoints WHERE map_id=?"),
  };

  // 경로 교체 저장 — 같은 map_id의 기존 경로를 지우고 새로 넣는다 (트랜잭션).
  // Waypoints는 이력이 아니라 "현재 경로"라 교체가 원칙이다
  // (기획서 7.1 — "지도 갱신 시 경로만 재정의한다").
  store.replaceRoute = db.transaction((map_id, waypoints) => {
    store.deleteWaypointsByMap.run(map_id);
    waypoints.forEach((w, i) => store.insertWaypoint.run({
      map_id,
      coord_x: w.coord_x,
      coord_y: w.coord_y,
      sequence_order: (w.sequence_order === undefined ? i + 1 : w.sequence_order),
    }));
  });
  return store;
}

if (require.main === module) {
  // npm run init-db — 스키마 생성 + 기본 로봇 등록만 하고 종료
  open().close();
  console.log(`[DONE] DB 초기화: ${DB_PATH}`);
}

module.exports = { open, createStore };
