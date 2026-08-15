#!/usr/bin/env bash
# MediaMTX 기동 — 운용자 PC에서 실행 (기획서 2.1 미디어 서버 블록)
set -e
cd "$(dirname "$0")"

BIN=./mediamtx
if [ ! -x "$BIN" ]; then
  echo "[FAIL] mediamtx 바이너리가 없습니다 — 수령 방법:"
  echo "  1. https://github.com/bluenviron/mediamtx/releases 접속"
  echo "  2. 운용자 PC용 linux_amd64 tar.gz 다운로드 (MIT 라이선스)"
  echo "  3. 이 폴더에 압축 해제 (mediamtx 실행파일 + LICENSE)"
  echo "  4. chmod +x mediamtx && ./run_media_server.sh"
  exit 1
fi

echo "[INFO] MediaMTX 기동 — WHIP/WHEP :8889 · HLS :8888 (mediamtx.yml)"
exec "$BIN" mediamtx.yml
