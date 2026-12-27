#!/bin/bash
# Run Django with ASGI server (Uvicorn) for async support
# This is REQUIRED for async views to work properly

cd "$(dirname "$0")"

echo "Starting Django with ASGI server (Uvicorn)..."
echo ""

uvicorn config.asgi:application --host 0.0.0.0 --port 8000 --reload
