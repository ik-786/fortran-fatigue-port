#!/bin/bash
# Reference solution: installs the Python port of FATLIF at /app/fatlif.py.
set -euo pipefail
APP_DIR="${APP_DIR:-/app}"
cp "$(dirname "$0")/fatlif.py" "$APP_DIR/fatlif.py"
