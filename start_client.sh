#!/usr/bin/env bash
# Nexa AI - Frontend Client Runner
set -e
cd "$(dirname "$0")/client"

echo "=========================================="
echo "  ✨ Starting Nexa AI Frontend (Vite)"
echo "  🌐 URL: http://localhost:5173"
echo "=========================================="

exec npm run dev
