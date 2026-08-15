-- TARC-V DB 스키마 — 기획서 7장 그대로 (테이블 4종 + 인덱스 전략)
-- MVP는 SQLite. 컬럼·열거값 명칭은 PDF 확정 — 변경 금지 (기획서 6.1)
-- ⚠status의 RETURN은 확장분(기획서 11장 ① — 엔진 상태기 필요분, 확인 대기)

CREATE TABLE IF NOT EXISTS Robots (
    robot_id      INTEGER PRIMARY KEY,
    status        TEXT NOT NULL DEFAULT 'IDLE'
                  CHECK (status IN ('IDLE','PATROL','CQB','RETURN','ERROR')),
    battery_level INTEGER,
    current_x     REAL,
    current_y     REAL
);

CREATE TABLE IF NOT EXISTS Missions (
    mission_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    robot_id      INTEGER NOT NULL REFERENCES Robots(robot_id),
    type          TEXT NOT NULL CHECK (type IN ('PATROL','CQB')),
    start_time    TEXT NOT NULL,
    end_time      TEXT
);

CREATE TABLE IF NOT EXISTS Alerts (
    alert_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    robot_id      INTEGER NOT NULL REFERENCES Robots(robot_id),
    threat_type   TEXT NOT NULL CHECK (threat_type IN ('PERSON','WEAPON')),
    image_url     TEXT NOT NULL,   -- 모든 Alert는 스냅샷 동반 (기획서 7.1 증거 보존)
    timestamp     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS Waypoints (
    waypoint_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    map_id         TEXT NOT NULL,   -- 지도 파일명과 일치 (Maps 테이블 부재 우회 — 11장 ②)
    coord_x        REAL NOT NULL,
    coord_y        REAL NOT NULL,
    sequence_order INTEGER NOT NULL
);

-- 인덱스 전략 (기획서 7.2 ✅)
CREATE INDEX IF NOT EXISTS idx_alerts_time      ON Alerts(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_robot     ON Alerts(robot_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_waypoints_route  ON Waypoints(map_id, sequence_order);
