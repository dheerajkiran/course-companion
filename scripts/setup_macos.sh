#!/bin/bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"
if ! command -v uv >/dev/null; then
  echo "Install uv from https://docs.astral.sh/uv/getting-started/installation/ first."
  exit 1
fi
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python --only-binary llama-cpp-python \
  --index-strategy unsafe-best-match \
  --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/metal \
  -r requirements.lock
.venv/bin/python scripts/download_models.py
.venv/bin/python -m course_companion --index
echo 'Ready. Double-click "Launch Course Companion.command" to start.'

