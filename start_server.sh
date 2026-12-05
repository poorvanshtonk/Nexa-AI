#!/usr/bin/env bash
# Nexa AI - Backend Server Runner
set -e
cd "$(dirname "$0")"

echo "=========================================="
echo "  🚀 Starting Nexa AI Backend Server"
echo "  📡 Port: 8000"
echo "  🐘 PostgreSQL: localhost:5002 (nexa_ai)"
echo "=========================================="

# Always use project virtual environment python
exec ./.venv/bin/python server.py
