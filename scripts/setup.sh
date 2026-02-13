#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 not found"
  exit 1
fi

if ! command -v pip3 >/dev/null 2>&1; then
  echo "[ERROR] pip3 not found"
  exit 1
fi

echo "[INFO] Installing dependencies"
pip3 install --user -r requirements.txt

if [ ! -f "config.yaml" ]; then
  cp config.example.yaml config.yaml
  echo "[INFO] Created config.yaml from config.example.yaml"
else
  echo "[INFO] config.yaml already exists (skipped)"
fi

echo "[INFO] Setup done"
echo "[NEXT] Edit config.yaml, then run: python3 run_weekly_report.py --check-config --config config.yaml"
