// TARC-V 텔레그램 경보 알림 — 경보 발생 시 스냅샷 사진 + 시청 링크를 폰으로 푸시
// (2026-08-18 앱 연동 결정: 별도 앱 개발 대신 텔레그램 봇 = 알림 채널,
//  실시간 시청 = media_server 모바일 브라우저 — README 설정 절 참고)
//
// 설정 (환경 변수 — 미설정이면 알림만 조용히 비활성, 서버는 정상 동작):
//   TELEGRAM_BOT_TOKEN  BotFather(@BotFather)로 발급한 봇 토큰
//   TELEGRAM_CHAT_ID    수신자 chat id — 봇에게 아무 메시지나 보낸 뒤
//                       https://api.telegram.org/bot<토큰>/getUpdates 로 확인
//   VIEWER_URL          경보 메시지에 붙일 시청 링크 (예: http://192.168.0.10:8889/tarc)
// Node 18 이상 전제 (fetch·FormData·Blob 내장).
"use strict";

const TOKEN = process.env.TELEGRAM_BOT_TOKEN;
const CHAT_ID = process.env.TELEGRAM_CHAT_ID;
const VIEWER_URL = process.env.VIEWER_URL || "";
const API_BASE = `https://api.telegram.org/bot${TOKEN}`;

const isEnabled = Boolean(TOKEN && CHAT_ID);

function buildCaption({ robot_id, threat_type, timestamp }) {
  const lines = [
    `[TARC-V 경보] ${threat_type} 탐지`,
    `로봇 ${robot_id} · ${timestamp || new Date().toISOString()}`,
  ];
  if (VIEWER_URL) lines.push(`실시간 영상: ${VIEWER_URL}`);
  return lines.join("\n");
}

// image_url이 상대 경로("/snapshots/…")면 c2_server 자신에게서 받는다 (온보드 경보).
// vision_server 경보는 절대 URL — LAN에서 그대로 수신 가능.
async function fetchSnapshot(imageUrl, localBase) {
  const url = imageUrl.startsWith("/") ? `${localBase}${imageUrl}` : imageUrl;
  const resp = await fetch(url);
  if (!resp.ok) throw new Error(`스냅샷 수신 실패 ${resp.status}`);
  return Buffer.from(await resp.arrayBuffer());
}

// 실패해도 절대 던지지 않는다 — 알림 실패가 경보 저장·중계를 막으면 안 된다.
async function sendAlert(alert, localBase) {
  if (!isEnabled) return;
  const caption = buildCaption(alert);
  const hasImage = Boolean(alert.image_url) && /^(\/|https?:)/.test(alert.image_url);
  try {
    if (!hasImage) throw new Error("스냅샷 없음");
    const jpeg = await fetchSnapshot(alert.image_url, localBase);
    const form = new FormData();
    form.append("chat_id", CHAT_ID);
    form.append("caption", caption);
    form.append("photo", new Blob([jpeg], { type: "image/jpeg" }), "alert.jpg");
    const resp = await fetch(`${API_BASE}/sendPhoto`, { method: "POST", body: form });
    if (!resp.ok) throw new Error(`sendPhoto ${resp.status}`);
  } catch (err) {
    try {
      // 사진 실패 시 문자만이라도 보낸다 — 경보 유실보다 낫다
      await fetch(`${API_BASE}/sendMessage`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ chat_id: CHAT_ID, text: caption }),
      });
      console.warn(`[WARN] 텔레그램 사진 전송 실패(문자로 대체): ${err.message}`);
    } catch (err2) {
      console.error(`[WARN] 텔레그램 알림 실패: ${err2.message}`);
    }
  }
}

module.exports = { isEnabled, sendAlert };
