#!/usr/bin/env bash
# Run ON the server, from the musicdl-suite directory.
# Creates a dedicated directory and a dedicated container; does not touch existing services.
set -euo pipefail

SUITE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TARGET="/opt/musicdl-cloud"

echo "==> Preparing $TARGET"
sudo mkdir -p "$TARGET"

echo "==> Copying cloud app (existing files in $TARGET are preserved)"
sudo cp -r "$SUITE_DIR/cloud/." "$TARGET/"

if [ ! -f "$TARGET/.env" ]; then
  echo "==> Creating .env from template"
  sudo cp "$SUITE_DIR/cloud/.env.example" "$TARGET/.env"
  echo "IMPORTANT: edit $TARGET/.env and set a strong MUSICDL_API_TOKEN before continuing."
  exit 1
fi

echo "==> Starting container"
cd "$TARGET"
sudo docker compose up -d --build

echo "==> Status"
sudo docker compose ps
echo "==> Health"
curl -fsS http://127.0.0.1:8765/api/health || true
