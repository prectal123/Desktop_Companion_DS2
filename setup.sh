#!/usr/bin/env bash
# setup.sh — 저장소 루트에 .venv를 만들고 패키지를 설치 (macOS / Linux). Windows는 docs/SETUP.md 참고
# 실행: ./setup.sh
set -euo pipefail
cd "$(dirname "$0")"

PY=""
for c in python3.11 python3.12 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if (3,9) <= sys.version_info[:2] <= (3,12) else 1)'; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "[FAIL] Python 3.9~3.12가 필요함 (mediapipe 제약). 3.11 권장 — macOS: brew install python@3.11" >&2
  exit 1
fi

echo "Python: $($PY --version)"
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip -q
.venv/bin/python -m pip install -r pc/requirements.txt -q
echo "[OK] 설치 완료. 다음: .venv/bin/python pc/tools/check_setup.py"
