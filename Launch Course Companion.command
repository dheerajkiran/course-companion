#!/bin/bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")" && pwd)"
cd "$project_dir"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export HF_HUB_DISABLE_TELEMETRY=1
export TOKENIZERS_PARALLELISM=false
if [ ! -x .venv/bin/python ]; then
  echo "Please follow the installation steps in README.md first."
  exit 1
fi
if [ -x /usr/bin/sandbox-exec ]; then
  exec /usr/bin/sandbox-exec -f scripts/offline.sb .venv/bin/python -m course_companion
fi
exec .venv/bin/python -m course_companion

