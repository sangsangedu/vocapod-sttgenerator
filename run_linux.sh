#!/usr/bin/env bash
set -euo pipefail
python3 -m venv venv || true
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# .env 로드
if [ -f .env ]; then
  export $(grep -v '^#' .env | xargs -d '\n')
fi

# ffmpeg가 없으면 apt로 안내(주: 설치는 문서에서 지시)
if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[WARN] ffmpeg 미설치. 시스템 ffmpeg 설치 권장: sudo apt-get update && sudo apt-get install -y ffmpeg"
fi

export PYTHONPATH=$(pwd)/server
python server/app.py
