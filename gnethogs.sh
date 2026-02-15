#!/bin/bash
# Launch gnethogs using system Python (required for GTK/gi bindings)
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$SCRIPT_DIR/run.py" "$@"
