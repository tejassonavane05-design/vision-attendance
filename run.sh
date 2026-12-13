#!/usr/bin/env bash
# Quick launcher for Face Recognition Attendance System
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$DIR"

# Free port 5000 if occupied by a previous lingering process
if command -v fuser >/dev/null 2>&1; then
    fuser -k 5000/tcp >/dev/null 2>&1 || true
fi

# Check if venv exists
if [ ! -d ".venv" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv .venv
    .venv/bin/pip install --upgrade pip
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python seed_demo_data.py
fi

echo "=========================================================="
echo "🎓 VisionAttendance: Face Recognition Attendance System"
echo "=========================================================="
echo "🌐 Starting web server at http://localhost:5000"
echo "💡 Press Ctrl+C at any time to stop the server."
echo "=========================================================="
exec .venv/bin/python app.py
